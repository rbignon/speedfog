"""Generate data/plugins/relay_boss_loot.json: the item lots each boss gives.

Which ItemLotParam_map rows a boss's defeat awards is fixed game data: the item
randomizer changes what a lot contains, not which lot a boss gives. This tool
reads that link from the item randomizer's own slot data,
writer/ItemRandomizerWrapper/diste/Base/itemslots_stable.txt (the file
SpeedFog's randomizations load, under the `stable` option), whose DebugText
lines name a lot and the entities it belongs to:

  - <item> - lot 10060[event enemy c0000_9020 (Sir Gideon Ofnir - id 11050850 - group ...) in m11_05_00_00 (...), event 1100 in common] <item>

A boss of the graph is identified by the `defeat_flag` of its cluster
(data/clusters.json), which is the boss's entity id for most bosses.
data/plugins/relay_boss_loot_overrides.toml completes the link by hand, keyed
by defeat flag:

  [lots]        the lot ids of a boss, used instead of those its entity id finds
                (for a boss whose reward lot names another entity)
  [extra_lots]  lot ids added to those of a boss (a defeat event that also
                awards another boss's reward)
  [rune_row]    the GameAreaParam row of the boss's rune reward, when it is not
                the defeat flag
  [no_loot]     a boss whose defeat awards no lot, with the reason

The table has one entry per defeat flag of the clusters, keyed by the flag
(decimal string), in ascending flag order: {"lots": [lot, ...], "rune_row": row},
`rune_row` only when overridden. A `no_loot` boss has an empty `lots`, which
tells a boss known to give nothing from a boss the table does not know. When a
flag of the clusters has neither lots nor a `no_loot` declaration, the tool
names it, leaves the table as it was and exits 1.

Usage: uv run python tools/generate_relay_boss_loot.py
"""

from __future__ import annotations

import json
import re
import sys
import tomllib
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
ITEMSLOTS_PATH = (
    ROOT
    / "writer"
    / "ItemRandomizerWrapper"
    / "diste"
    / "Base"
    / "itemslots_stable.txt"
)
CLUSTERS_PATH = ROOT / "data" / "clusters.json"
OVERRIDES_PATH = ROOT / "data" / "plugins" / "relay_boss_loot_overrides.toml"
TABLE_PATH = ROOT / "data" / "plugins" / "relay_boss_loot.json"

# A map lot followed by its bracketed entity list. An `enemy lot` is an
# ItemLotParam_enemy row (a drop table): its id would name an unrelated row of
# ItemLotParam_map, so it is not matched.
_MAP_LOT_RE = re.compile(r"(?<!enemy )\blot (\d+)\[")
_ENTITY_ID_RE = re.compile(r" - id (\d+)")


def _bracket_body(line: str, open_index: int) -> str:
    """The text inside the bracket opened at `open_index`, nested brackets and
    parentheses included."""
    depth = 0
    for i in range(open_index, len(line)):
        if line[i] in "[(":
            depth += 1
        elif line[i] in "])":
            depth -= 1
            if depth == 0:
                return line[open_index + 1 : i]
    raise ValueError(f"unbalanced bracket in: {line}")


def _top_level_items(body: str) -> list[str]:
    """Split a bracket body on the `, ` separators outside nested brackets."""
    items: list[str] = []
    depth = 0
    start = 0
    for i, ch in enumerate(body):
        if ch in "[(":
            depth += 1
        elif ch in "])":
            depth -= 1
        elif depth == 0 and body.startswith(", ", i):
            items.append(body[start:i])
            start = i + 2
    items.append(body[start:])
    return items


def parse_boss_lots(text: str) -> dict[int, list[int]]:
    """Map each enemy entity id to the ItemLotParam_map lots that name it.

    A lot that names several enemies goes to each of them. Assets, events and
    unknown entities in the same bracket are not enemies and get nothing.
    """
    lots: dict[int, set[int]] = {}
    for line in text.splitlines():
        for match in _MAP_LOT_RE.finditer(line):
            lot = int(match.group(1))
            for item in _top_level_items(_bracket_body(line, match.end() - 1)):
                if not item.removeprefix("event ").startswith("enemy "):
                    continue
                entity = _ENTITY_ID_RE.search(item)
                if entity:
                    lots.setdefault(int(entity.group(1)), set()).add(lot)
    return {entity: sorted(entity_lots) for entity, entity_lots in lots.items()}


def cluster_defeat_flags(clusters: object) -> dict[int, str]:
    """Every positive integer under a `defeat_flag` key, with the id of the
    cluster that holds it (the first one when two clusters share a flag)."""
    flags: dict[int, str] = {}

    def walk(node: object, owner: str) -> None:
        if isinstance(node, dict):
            node_id = node.get("id")
            if isinstance(node_id, str):
                owner = node_id
            flag = node.get("defeat_flag")
            if isinstance(flag, int) and not isinstance(flag, bool) and flag > 0:
                flags.setdefault(flag, owner)
            for value in node.values():
                walk(value, owner)
        elif isinstance(node, list):
            for value in node:
                walk(value, owner)

    walk(clusters, "")
    return flags


def build_table(
    lots_by_entity: dict[int, list[int]],
    flags: dict[int, str],
    overrides: dict[str, Any],
) -> tuple[dict[str, dict[str, Any]], list[int]]:
    """The table for `flags`, and the flags that have neither lots nor a
    `no_loot` declaration, both in ascending flag order."""
    lot_overrides = overrides.get("lots", {})
    extra_lots = overrides.get("extra_lots", {})
    rune_rows = overrides.get("rune_row", {})
    no_loot = overrides.get("no_loot", {})
    table: dict[str, dict[str, Any]] = {}
    missing: list[int] = []
    for flag in sorted(flags):
        key = str(flag)
        lots = lot_overrides.get(key, lots_by_entity.get(flag, []))
        extra = extra_lots.get(key, [])
        if key in no_loot:
            if lots or extra or key in rune_rows:
                raise ValueError(
                    f"defeat flag {flag} is declared no_loot"
                    " but has lots, extra lots or a rune row"
                )
            table[key] = {"lots": []}
            continue
        if not lots:
            if extra:
                raise ValueError(
                    f"defeat flag {flag} has extra lots but no lots of its own"
                )
            missing.append(flag)
            continue
        entry: dict[str, Any] = {"lots": sorted(set(lots) | set(extra))}
        if key in rune_rows:
            entry["rune_row"] = rune_rows[key]
        table[key] = entry
    return table, missing


def main() -> int:
    lots_by_entity = parse_boss_lots(ITEMSLOTS_PATH.read_text(encoding="utf-8"))
    flags = cluster_defeat_flags(json.loads(CLUSTERS_PATH.read_text(encoding="utf-8")))
    overrides = tomllib.loads(OVERRIDES_PATH.read_text(encoding="utf-8"))
    table, missing = build_table(lots_by_entity, flags, overrides)

    overridden = sorted(
        flag
        for flag in flags
        if any(
            str(flag) in overrides.get(section, {})
            for section in ("lots", "extra_lots", "rune_row")
        )
    )
    no_loot = sorted(
        flag for flag in flags if str(flag) in overrides.get("no_loot", {})
    )
    found = sorted(flag for flag in flags if flag in lots_by_entity)
    print(f"{len(flags)} defeat flags in the clusters")
    print(f"found by entity id: {len(found)}")
    print(f"overridden: {len(overridden)} {overridden}")
    print(f"no_loot: {len(no_loot)} {no_loot}")
    if missing:
        print(f"no lot and no override for {len(missing)} flags:", file=sys.stderr)
        for flag in missing:
            print(f"  {flag} ({flags[flag]})", file=sys.stderr)
        return 1

    TABLE_PATH.write_text(json.dumps(table, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {len(table)} bosses to {TABLE_PATH.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
