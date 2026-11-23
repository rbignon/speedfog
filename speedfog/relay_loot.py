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


def _boss_flags(graph: dict[str, Any]) -> set[int]:
    """The defeat flags whose loot the build exports.

    Those of the kills the racing server counts: the ``defeat_flag`` of every
    node but the final boss (a ``final_boss`` node, or a flag equal to
    ``finish_boss_defeat_flag``), less a flag two of those nodes carry, which
    cannot tell which arena was cleared.
    """
    nodes = graph.get("nodes")
    if not isinstance(nodes, dict):
        return set()
    finish_flag = graph.get("finish_boss_defeat_flag")
    seen: set[int] = set()
    shared: set[int] = set()
    for node in nodes.values():
        if not isinstance(node, dict) or node.get("type") == "final_boss":
            continue
        flag = node.get("defeat_flag")
        if not isinstance(flag, int) or isinstance(flag, bool) or flag <= 0:
            continue
        if flag == finish_flag:
            continue
        if flag in seen:
            shared.add(flag)
        seen.add(flag)
    return seen - shared


def remove_relay_loot(loot_path: Path) -> None:
    """Delete the side file when it exists.

    Raises:
        RelayLootError: the file exists and cannot be deleted.
    """
    try:
        loot_path.unlink(missing_ok=True)
    except OSError as e:
        raise RelayLootError(f"cannot delete {loot_path.name}: {e}") from e


def patch_graph_relay_loot(graph_path: Path, loot_path: Path) -> int:
    """Set ``relay.loot`` in graph.json from the side file, then delete it.

    Returns the number of loot entries merged.

    Raises:
        RelayLootError: the side file is missing, unreadable or malformed, a
            received_flag falls outside the loot flag range, graph.json is
            unreadable or has no relay block, the loot's keys are not the
            graph's boss flags, or a file cannot be written or deleted.
    """
    if not loot_path.is_file():
        raise RelayLootError(
            f"{loot_path.name} not found: FogModWrapper did not write the relay loot"
        )
    try:
        loot: Any = json.loads(loot_path.read_text(encoding="utf-8"))
    except OSError as e:
        raise RelayLootError(f"cannot read {loot_path.name}: {e}") from e
    except ValueError as e:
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

    try:
        with open(graph_path, encoding="utf-8") as f:
            graph: Any = json.load(f)
    except OSError as e:
        raise RelayLootError(f"cannot read {graph_path.name}: {e}") from e
    except ValueError as e:
        raise RelayLootError(f"{graph_path.name} is not valid JSON: {e}") from e
    if not isinstance(graph, dict):
        raise RelayLootError(f"{graph_path.name} must be a JSON object")
    relay = graph.get("relay")
    if not isinstance(relay, dict):
        raise RelayLootError(
            f"{graph_path.name} has no relay block to merge the loot into"
        )

    # One entry per boss kill the racing server counts, no more, no less.
    expected = {str(flag) for flag in _boss_flags(graph)}
    missing = sorted(expected - loot.keys(), key=int)
    excess = sorted(loot.keys() - expected)
    if missing or excess:
        raise RelayLootError(
            f"{loot_path.name} does not match the boss flags of {graph_path.name}: "
            f"missing [{', '.join(missing)}], in excess [{', '.join(excess)}]"
        )

    relay["loot"] = loot
    try:
        with open(graph_path, "w", encoding="utf-8") as f:
            json.dump(graph, f, indent=2)
    except OSError as e:
        raise RelayLootError(f"cannot write {graph_path.name}: {e}") from e

    remove_relay_loot(loot_path)
    return len(loot)
