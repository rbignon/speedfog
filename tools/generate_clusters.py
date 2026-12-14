#!/usr/bin/env python3
"""
Generate clusters.json from FogRando's fog.txt.

A cluster is a group of zones connected by world connections. Once a player
enters a cluster through an entry_fog, they have access to all exit_fogs.

Usage:
    python generate_clusters.py fog.txt clusters.json [--metadata zone_metadata.toml]
    python generate_clusters.py data/fog.txt data/clusters.json --metadata data/zone_metadata.toml
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
import tomllib
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

_PHASE_SUFFIX_RE = re.compile(r" \d+$")

_BOSS_CLASSES = {
    "Boss",
    "MinorBoss",
    "Miniboss",
    "Evergaol",
    "DragonMiniboss",
    "NightMiniboss",
}

# =============================================================================
# Data Structures
# =============================================================================


@dataclass
class WorldConnection:
    """A connection between two areas via world transition (To: section)."""

    target_area: str
    text: str
    tags: list[str] = field(default_factory=list)
    cond: str | None = None

    @property
    def is_drop(self) -> bool:
        """Check if this is a one-way drop connection."""
        return "drop" in [t.lower() for t in self.tags]


@dataclass
class AreaData:
    """Parsed area from fog.txt Areas section."""

    name: str
    text: str
    maps: list[str]
    tags: list[str]
    to_connections: list[WorldConnection] = field(default_factory=list)
    has_boss: bool = False  # True if zone has BossTrigger (boss fight zone)
    defeat_flag: int = 0  # DefeatFlag from fog.txt (boss defeat event flag)
    boss_text: str = ""  # BossText from fog.txt (boss name, when Text is a location)


@dataclass
class FogSide:
    """One side (A or B) of a fog gate."""

    area: str
    text: str
    tags: list[str] = field(default_factory=list)
    cond: str | None = None
    warp_bonfire: int | None = None

    def requires_own_zone(self) -> bool:
        """Check if this side requires already being in its own zone.

        When Cond contains the same zone as Area, it means you must already
        have access to that zone to use this side. This typically indicates
        a one-way drop or internal passage - NOT a valid entry point.

        Examples:
        - AEG099_002_9000 ASide: Area=volcano_town, Cond=volcano_town
          -> "can be reached from main town dropping down" = one-way drop
        """
        if not self.cond or not self.area:
            return False

        # Tokenize condition, removing operators and parentheses
        tokens = self.cond.replace("(", " ").replace(")", " ").split()
        condition_zones = {
            t.lower() for t in tokens if t.upper() not in ("OR", "AND", "OR3")
        }

        # If the condition contains only this zone, it's a self-requirement
        return self.area.lower() in condition_zones


@dataclass
class FogData:
    """Parsed fog gate from Entrances or Warps section."""

    name: str
    fog_id: int
    aside: FogSide
    bside: FogSide
    text: str = ""  # Gate-level Text from fog.txt (human-readable name)
    tags: list[str] = field(default_factory=list)
    split_from: str | None = None  # SplitFrom field (ashen alternates)
    location: int | None = None  # Location field from fog.txt (entity ID in MSB)
    map_id: str = ""  # Area field from fog.txt (the map containing this gate)

    @property
    def has_warp_bonfire(self) -> bool:
        """Check if this fog's ASide uses a WarpBonfire (bonfire-sit warp)."""
        return self.aside.warp_bonfire is not None

    @property
    def is_split(self) -> bool:
        """Check if this fog is a split/alternate of another fog.

        Split fogs (e.g., ashen capital versions) share the same logical
        connection as their canonical counterpart in FogMod's graph.
        They should not be used as separate entry/exit points.
        """
        return self.split_from is not None

    @property
    def is_unique(self) -> bool:
        """Unique fogs are one-way (ASide=exit, BSide=entry)."""
        return "unique" in [t.lower() for t in self.tags]

    @property
    def is_uniquegate(self) -> bool:
        """Uniquegate fogs are sending gates that can be coupled bidirectionally."""
        return "uniquegate" in [t.lower() for t in self.tags]

    @property
    def is_norandom(self) -> bool:
        """Non-randomizable fogs should be excluded."""
        tags_lower = [t.lower() for t in self.tags]
        # norandom/unused: explicitly non-randomizable
        # segmentonly: only valid within a connected segment, not as independent connections
        # openremove: FogMod marks these unused+remove in crawl mode
        #   (e.g., Rold Lift uniquegates) — not in FogMod's graph
        # Note: "baseonly" is NOT filtered here. FogMod only marks baseonly
        # entrances unused when ExcludeMode == Base (Graph.cs:1279-1283),
        # which SpeedFog doesn't set. These entrances create valid edges
        # in FogMod's graph (e.g., 12052021 Pureblood Knight's Medal → mohgwyn).
        return (
            "norandom" in tags_lower
            or "unused" in tags_lower
            or "segmentonly" in tags_lower
            or "openremove" in tags_lower
        )

    @property
    def is_major(self) -> bool:
        """Major fogs are significant boss fog gates (Godrick, Margit, etc.)."""
        return "major" in [t.lower() for t in self.tags]

    @property
    def zone_pair(self) -> frozenset[str]:
        """Return the pair of zones this fog connects (for grouping)."""
        return frozenset({self.aside.area, self.bside.area})


@dataclass
class ZoneFogs:
    """Entry and exit fogs for a zone."""

    entry_fogs: list[FogData] = field(default_factory=list)
    exit_fogs: list[FogData] = field(default_factory=list)


@dataclass
class Cluster:
    """A cluster of connected zones."""

    zones: frozenset[str]
    entry_fogs: list[dict] = field(default_factory=list)
    exit_fogs: list[dict] = field(default_factory=list)
    cluster_type: str = ""
    weight: float = 0.0
    # Per-band weights (early, mid, late) of a major boss arena whose
    # metadata declares them; None for a flat weight. ``weight`` then holds
    # the mid value.
    weights: tuple[float, float, float] | None = None
    cluster_id: str = ""
    defeat_flag: int = 0
    allow_entry_as_exit: bool = False
    # Zones that are entry-only: reachable as entry but not reachable
    # back from deep zones (e.g. preboss zone with a one-way drop to boss).
    oneway_entry_zones: frozenset[str] = field(default_factory=frozenset)
    proximity_groups: list[list[str]] = field(default_factory=list)
    primary_zone: str = ""
    allowed_entries: list[str] = field(default_factory=list)
    allowed_exits: list[str] = field(default_factory=list)
    # [clusters.<id>] display_name override; empty means fall back to
    # _pick_display_name's heuristic (see clusters_to_json).
    display_name_override: str = ""


# =============================================================================
# Key Items (conditions that are items = guaranteed connection)
# =============================================================================

# Key items extracted from fog.txt KeyItems section
# When a world connection has a Cond with these items, the connection is guaranteed
# because SpeedFog gives all key items at start
KEY_ITEMS = {
    "academyglintstonekey",
    "carianinvertedstatue",
    "cursemarkofdeath",
    "darkmoonring",
    "dectusmedallionleft",
    "dectusmedallionright",
    "discardedpalacekey",
    "drawingroomkey",
    "haligtreesecretmedallionleft",
    "haligtreesecretmedallionright",
    "imbuedswordkey",
    "purebloodknightsmedal",
    "roldmedallion",
    "runegodrick",
    "runemalenia",
    "runemohg",
    "runemorgott",
    "runeradahn",
    "runerennala",
    "runerykard",
    "rustykey",
    # DLC key items
    "omother",
    "welldepthskey",
    "gaolupperlevelkey",
    "gaollowerlevelkey",
    "holeladennecklace",
    "messmerskindling",
    # treekindling gates warp 20012020 (Enir-Ilim entry); SpeedFog wires connections explicitly, so treat it as guaranteed (matches [config_vars] treekindling=true in game_tweaks.toml)
    "treekindling",
    # Special pass items (always available)
    "scalepass",
    "logicpass",
    # ConfigVar aliases (composite conditions guaranteed when all items given)
    "runes_leyndell",  # OR2 of Great Runes — all given at start
    "runes_rold",  # roldmedallion — given at start
    "runes_end",  # TRUE — always satisfied
}

# Tags that mark DLC content
DLC_TAGS = {"dlc", "dlc1", "dlc2", "dlconly"}

# Tags that mark overworld areas
OVERWORLD_TAG = "overworld"
# `crawlclosed` marks overworld zones bounded by fog gates (currently the Rauh
# ruins). Mirrors author intent from fog.txt; FogMod itself does not read this
# tag, but its semantics align with our area-level filter bypass.
CRAWLCLOSED_TAG = "crawlclosed"

# Tags to exclude areas (note: crawlonly AREAS are evergaol-style internal selfwarp
# destinations, not regular zones — different from crawlonly WARPS which are valid fogs)
EXCLUDE_TAGS = {"unused", "crawlonly", "evergaol"}

# Dungeon-entrance-only warp tags — FogMod marks these as unused in crawl mode
# with req_backportal=true (Graph.cs:1069-1076)
_DUNGEON_ONLY_TAGS = frozenset({"caveonly", "catacombonly", "forgeonly", "gaolonly"})

# =============================================================================
# FogMod IsCore simulation (for unique warp edge classification)
# =============================================================================

# Tags that FogMod treats as "optional" — nodes/warps with these tags are non-core
# unless the corresponding req_* option is enabled.
# Source: FogMod Graph.cs IsCore checks
FOGMOD_OPTIONAL_TAGS = frozenset(
    {
        "underground",
        "colosseum",
        "divine",
        "belfries",
        "graveyard",
        "evergaol",
        "open",
        "cave",
        "tunnel",
        "catacomb",
        "grave",
        "cellar",
        "gaol",
        "forge",
        "rauhruins",  # DLC: separate check in Graph.cs:1177-1180
    }
)

# req_* options that SpeedFog enables (making their tags core).
# Tags in FOGMOD_OPTIONAL_TAGS that have a matching req_* here will be core.
SPEEDFOG_REQ_OPTIONS = frozenset(
    {
        "req_graveyard",
        "req_dungeon",
        "req_cave",
        "req_tunnel",
        "req_catacomb",
        "req_grave",
        "req_forge",
        "req_gaol",
        "req_legacy",
        "req_major",
        "req_underground",
        "req_minorwarp",
        "req_rauhruins",
    }
)


def _is_side_core(fog: FogData, side: FogSide) -> bool:
    """Check if one side of a unique warp is core in FogMod's graph.

    A side is core (always included) unless it has optional tags whose
    corresponding req_* options are not enabled by SpeedFog.

    This is a simplified simulation of FogMod's IsCore logic (Graph.cs).
    It does not model the minorwarp special case (Graph.cs:1159-1161) since
    minorwarp and unique are mutually exclusive warp types in fog.txt.
    It also does not model req_all (SpeedFog does not set it).

    Args:
        fog: The fog gate (provides gate-level tags)
        side: The specific side (ASide or BSide) to check

    Returns:
        True if this side is core (FogMod will include it)
    """
    all_tags = {t.lower() for t in fog.tags} | {t.lower() for t in side.tags}

    # Crawl mode checks (Graph.cs:1167-1176).
    # Order matters: open takes precedence, neveropen is else-if.
    if "open" in all_tags:
        return False
    if "neveropen" in all_tags:
        return True

    # Check intersection with optional tags
    optional_matches = all_tags & FOGMOD_OPTIONAL_TAGS

    if not optional_matches:
        return True  # No optional tags → core by default

    # Core if at least one matching optional tag has req_* in SpeedFog's options
    return any(f"req_{tag}" in SPEEDFOG_REQ_OPTIONS for tag in optional_matches)


def is_warp_edge_active(fog: FogData) -> bool:
    """Check if FogMod will create an edge for a unique warp.

    FogMod only creates edges when BOTH sides of a warp are core.
    Unique warps where at least one side is non-core (e.g., divine towers,
    DLC opensplit) won't have edges and must be marked as disabled.

    Args:
        fog: A unique fog gate from fog.txt

    Returns:
        True if both sides are core → FogMod creates an edge → usable exit
    """
    return _is_side_core(fog, fog.aside) and _is_side_core(fog, fog.bside)


# Zone name prefixes to exclude (reserved for future use)
EXCLUDE_ZONE_PREFIXES: set[str] = set()


# =============================================================================
# Parsing Functions
# =============================================================================


def parse_tags(tags_raw: Any) -> list[str]:
    """Parse tags from fog.txt (can be string or list)."""
    if not tags_raw:
        return []
    if isinstance(tags_raw, str):
        return tags_raw.split()
    if isinstance(tags_raw, list):
        return tags_raw
    return []


def parse_world_connection(conn_data: dict) -> WorldConnection:
    """Parse a To: connection entry."""
    return WorldConnection(
        target_area=conn_data.get("Area", ""),
        text=conn_data.get("Text", ""),
        tags=parse_tags(conn_data.get("Tags")),
        cond=conn_data.get("Cond"),
    )


def parse_area(area_data: dict) -> AreaData:
    """Parse an area entry from the Areas section."""
    maps_raw = area_data.get("Maps", "")
    maps = maps_raw.split() if isinstance(maps_raw, str) else maps_raw or []

    to_connections = []
    for conn in area_data.get("To", []) or []:
        to_connections.append(parse_world_connection(conn))

    # Check if zone has a boss (BossTrigger field present)
    has_boss = "BossTrigger" in area_data

    # Extract DefeatFlag (boss defeat event flag, e.g., 19000800 for Elden Beast)
    defeat_flag = int(area_data.get("DefeatFlag", 0))

    return AreaData(
        name=area_data.get("Name", ""),
        text=area_data.get("Text", ""),
        maps=maps,
        tags=parse_tags(area_data.get("Tags")),
        to_connections=to_connections,
        has_boss=has_boss,
        defeat_flag=defeat_flag,
        boss_text=area_data.get("BossText", ""),
    )


def parse_fog_side(side_data: dict) -> FogSide:
    """Parse ASide or BSide of a fog gate."""
    return FogSide(
        area=side_data.get("Area", ""),
        text=side_data.get("Text", ""),
        tags=parse_tags(side_data.get("Tags")),
        cond=side_data.get("Cond"),
        warp_bonfire=side_data.get("WarpBonfire"),
    )


def parse_fog(fog_data: dict) -> FogData:
    """Parse an entrance or warp entry.

    Note: YAML parses names like "30052840_30051890" as integers (Python allows
    underscores in numeric literals). We reconstruct the underscore from ID and
    Location fields when this happens.
    """
    name = fog_data.get("Name", "")
    fog_id = fog_data.get("ID", 0)
    location = fog_data.get("Location")

    # Reconstruct underscore-separated names that YAML parsed as integers
    # Pattern: Name = "{ID}_{Location}" for backportals and paired warps
    if isinstance(name, int) and location is not None:
        expected_concat = int(f"{fog_id}{location}")
        if name == expected_concat:
            name = f"{fog_id}_{location}"

    return FogData(
        name=str(name),
        fog_id=fog_id,
        aside=parse_fog_side(fog_data.get("ASide", {})),
        bside=parse_fog_side(fog_data.get("BSide", {})),
        text=fog_data.get("Text", ""),
        tags=parse_tags(fog_data.get("Tags")),
        split_from=fog_data.get("SplitFrom"),
        location=int(location) if location is not None else None,
        map_id=fog_data.get("Area", ""),
    )


def parse_fog_txt(path: Path) -> dict[str, Any]:
    """
    Parse fog.txt and extract areas, entrances, warps, and key items.

    Returns dict with:
        areas: dict[name, AreaData]
        entrances: list[FogData]
        warps: list[FogData]
        key_items: set[str]
    """
    with open(path, encoding="utf-8") as f:
        data = yaml.safe_load(f)

    # Parse areas
    areas: dict[str, AreaData] = {}
    for area_raw in data.get("Areas", []):
        area = parse_area(area_raw)
        if area.name:
            areas[area.name] = area

    # Parse entrances
    entrances: list[FogData] = []
    for fog_raw in data.get("Entrances", []):
        fog = parse_fog(fog_raw)
        if fog.name:
            entrances.append(fog)

    # Parse warps
    warps: list[FogData] = []
    for fog_raw in data.get("Warps", []):
        fog = parse_fog(fog_raw)
        if fog.name:
            warps.append(fog)

    # Parse key items
    key_items: set[str] = set()
    for item in data.get("KeyItems", []):
        name = item.get("Name", "")
        if name:
            key_items.add(name.lower())

    return {
        "areas": areas,
        "entrances": entrances,
        "warps": warps,
        "key_items": key_items,
    }


# =============================================================================
# World Graph Building
# =============================================================================


@dataclass
class WorldGraph:
    """Directed graph of world connections between areas."""

    # edges[from_area] = list of (to_area, is_bidirectional)
    edges: dict[str, list[tuple[str, bool]]] = field(
        default_factory=lambda: defaultdict(list)
    )

    def add_edge(self, from_area: str, to_area: str, bidirectional: bool) -> None:
        """Add an edge to the graph."""
        self.edges[from_area].append((to_area, bidirectional))
        if bidirectional:
            self.edges[to_area].append((from_area, True))

    def has_unidirectional_edge(self, from_area: str, to_area: str) -> bool:
        """Check if there's a unidirectional edge from from_area to to_area."""
        for target, bidir in self.edges[from_area]:
            if target == to_area and not bidir:
                return True
        return False

    def get_reachable(self, start: str) -> set[str]:
        """Get all areas reachable from start via outgoing edges."""
        visited: set[str] = set()
        stack = [start]

        while stack:
            current = stack.pop()
            if current in visited:
                continue
            visited.add(current)

            for target, _ in self.edges[current]:
                if target not in visited:
                    stack.append(target)

        visited.discard(start)  # Don't include start in result
        return visited

    def get_reachable_within(
        self, starts: set[str], allowed: frozenset[str]
    ) -> set[str]:
        """Get all zones reachable from starts, only traversing zones in allowed."""
        visited: set[str] = set()
        stack = [s for s in starts if s in allowed]

        while stack:
            current = stack.pop()
            if current in visited:
                continue
            visited.add(current)

            for target, _ in self.edges[current]:
                if target not in visited and target in allowed:
                    stack.append(target)

        return visited


def is_condition_guaranteed(cond: str | None, key_items: set[str]) -> bool:
    """
    Check if a condition is guaranteed (no condition, or all tokens are key items).

    Condition format examples:
    - "rustykey"
    - "OR scalepass rustykey"
    - "OR ( AND scalepass imbued_base ) ( AND logicpass imbued_base_any )"
    - "academy_entrance" (zone condition - NOT guaranteed)
    """
    if cond is None:
        return True

    # Tokenize, removing parentheses
    tokens = cond.replace("(", " ").replace(")", " ").split()

    # Filter out logical operators
    items = [t.lower() for t in tokens if t.upper() not in ("OR", "AND")]

    if not items:
        return True

    # If any token looks like a zone (not in key_items), it's a zone condition
    # Zone conditions are NOT guaranteed for cluster purposes
    return all(item in key_items for item in items)


def build_world_graph(
    areas: dict[str, AreaData],
    key_items: set[str],
    allowed_zones: set[str] | None = None,
    no_drop_to: dict[str, set[str]] | None = None,
) -> WorldGraph:
    """
    Build a directed graph of world connections.

    Rules:
    - Drop tag -> unidirectional
    - Cond with zone -> skip (not relevant for clusters)
    - Cond with items only -> bidirectional (items are given)
    - No cond -> check if reverse connection exists
    - Only include edges where both zones are in allowed_zones (if specified)
    - no_drop_to cut -> outgoing connection removed entirely; reverse edge
      loses its bidirectional counterpart and becomes unidirectional
    """
    graph = WorldGraph()

    # First pass: collect all connections
    connections: list[tuple[str, str, bool]] = []  # (from, to, is_drop)

    for area_name, area in areas.items():
        # Skip if source zone not in allowed set
        if allowed_zones is not None and area_name not in allowed_zones:
            continue

        for conn in area.to_connections:
            if not conn.target_area:
                continue

            # Skip if target zone not in allowed set
            if allowed_zones is not None and conn.target_area not in allowed_zones:
                continue

            # Skip connections with crawlonly tag
            if "crawlonly" in [t.lower() for t in conn.tags]:
                continue

            # Per-zone metadata cut (no_drop_to): skip outgoing connections
            # to listed targets. Cutting here also demotes the reverse edge
            # to unidirectional via the conn_set reverse lookup below.
            if no_drop_to and conn.target_area in no_drop_to.get(area_name, ()):
                continue

            # Check if it's a drop (unidirectional)
            is_drop = conn.is_drop

            # Check condition
            if conn.cond:
                if not is_condition_guaranteed(conn.cond, key_items):
                    # Zone condition - skip for cluster building
                    continue

            connections.append((area_name, conn.target_area, is_drop))

    # Build lookup for reverse connections
    conn_set: set[tuple[str, str]] = {(f, t) for f, t, _ in connections}

    # Add edges to graph
    for from_area, to_area, is_drop in connections:
        if is_drop:
            # Unidirectional drop
            graph.add_edge(from_area, to_area, bidirectional=False)
        else:
            # Check if bidirectional (has reverse connection)
            has_reverse = (to_area, from_area) in conn_set
            graph.add_edge(from_area, to_area, bidirectional=has_reverse)

    return graph


def find_defeat_flag(
    start_zone: str,
    areas: dict[str, AreaData],
    all_fogs: list[FogData],
    max_depth: int = 5,
) -> int:
    """Find a DefeatFlag reachable from start_zone via Area.To and norandom fogs.

    Some boss clusters (e.g., leyndell_erdtree) don't have a DefeatFlag on their
    own zone. The actual boss zone is reachable via:
    1. Area.To transitions (unconditional traversal, ignoring Cond)
    2. Norandom fog gates (ASide → BSide)

    For leyndell_erdtree: leyndell_erdtree → (Area.To) → leyndell2_erdtree
    → (norandom fog BSide) → erdtree (DefeatFlag: 19000800)

    Args:
        start_zone: Zone name to start traversal from
        areas: All parsed areas
        all_fogs: All parsed fogs (entrances + warps)
        max_depth: Maximum traversal depth

    Returns:
        First defeat_flag > 0 found, or 0 if none reachable
    """
    # Build norandom fog adjacency: zone → set of reachable zones via norandom fogs
    norandom_adj: dict[str, set[str]] = defaultdict(set)
    for fog in all_fogs:
        if not fog.is_norandom:
            continue
        # ASide → BSide traversal (norandom fogs are fixed connections)
        if fog.aside.area and fog.bside.area:
            norandom_adj[fog.aside.area].add(fog.bside.area)

    visited: set[str] = set()
    frontier = [start_zone]

    for _ in range(max_depth):
        next_frontier: list[str] = []
        for zone in frontier:
            if zone in visited:
                continue
            visited.add(zone)

            area = areas.get(zone)
            if area is None:
                continue

            # Check if this zone has a defeat flag
            if area.defeat_flag > 0:
                return area.defeat_flag

            # Follow Area.To transitions (unconditionally)
            for conn in area.to_connections:
                if conn.target_area and conn.target_area not in visited:
                    next_frontier.append(conn.target_area)

            # Follow norandom fog gates (ASide → BSide)
            for target in norandom_adj.get(zone, set()):
                if target not in visited:
                    next_frontier.append(target)

        if not next_frontier:
            break
        frontier = next_frontier

    return 0


# =============================================================================
# Fog Classification
# =============================================================================


def has_cross_zone_cond(side: FogSide, key_items: set[str]) -> bool:
    """Check if a side has a Cond that depends on OTHER zones being reached.

    Self-referencing conds (area == cond token) are drop indicators — you must
    already be in the zone to use this side.  These are fine for exits.

    Cross-zone conds (e.g., "OR altus outskirts gelmir") mean the gate is
    controlled by vanilla activation events we can't guarantee (e.g., the
    Redmane festival flag).  These must be excluded.

    Returns True when the cond has non-key-item tokens referencing other zones.
    """
    if side.cond is None:
        return False

    tokens = side.cond.replace("(", " ").replace(")", " ").split()
    items = [t.lower() for t in tokens if t.upper() not in ("OR", "AND")]

    if not items:
        return False

    # Remove the side's own area (self-referencing = drop, not cross-zone)
    cross_zone = [t for t in items if t != side.area.lower()]

    if not cross_zone:
        return False

    # If remaining tokens are all key items, the condition is guaranteed
    return not all(item in key_items for item in cross_zone)


def classify_fogs(
    entrances: list[FogData],
    warps: list[FogData],
    areas: dict[str, AreaData] | None = None,
    opensplit_warp_ids: set[str] | None = None,
) -> dict[str, ZoneFogs]:
    """
    Classify fogs as entry/exit for each zone.

    Rules:
    - Skip norandom fogs
    - Unique fogs: ASide = exit only, BSide = entry only
    - Uniquegate pairs: coupled as single bidirectional connection
    - Normal fogs: both sides are entry + exit

    Args:
        entrances: bidirectional fog gates from fog.txt Entrances
        warps: one-way warps from fog.txt Warps
        areas: optional area dict for downstream filtering
        opensplit_warp_ids: warp Names to treat as if tagged 'opensplit'.
            Mirrors FogMod's opensplit handling (Graph.cs:1257-1266): for a
            unique warp with one core and one non-core side, only the core
            side keeps an edge in the graph, instead of dropping the entire
            warp. Used to promote sending gates that FogRando did not tag
            opensplit upstream (e.g., 15002600 to Haligtree).
    """
    opensplit_warp_ids = opensplit_warp_ids or set()
    zone_fogs: dict[str, ZoneFogs] = defaultdict(ZoneFogs)

    all_fogs = entrances + warps

    # Group uniquegate fogs by zone pair to detect coupled sending gates
    # Each pair of zones should only produce ONE bidirectional connection
    uniquegate_by_zones: dict[frozenset[str], list[FogData]] = defaultdict(list)
    processed_uniquegate_pairs: set[frozenset[str]] = set()

    for fog in all_fogs:
        if fog.is_norandom:
            continue
        if fog.is_uniquegate and not fog.is_unique:
            # Collect uniquegate fogs for pairing
            uniquegate_by_zones[fog.zone_pair].append(fog)

    for fog in all_fogs:
        if fog.is_norandom:
            continue

        # Skip split/alternate fogs (e.g., ashen capital versions)
        # They share the same logical connection as their canonical counterpart
        if fog.is_split:
            continue

        tags_lower = [t.lower() for t in fog.tags]
        aside_tags_lower = [t.lower() for t in fog.aside.tags]
        bside_tags_lower = [t.lower() for t in fog.bside.tags]

        # Note: crawlonly warps are valid in SpeedFog (crawl=true).
        # FogMod only marks them unused when !crawl (Graph.cs:1048-1050).
        # We keep them as they create valid edges in FogMod's graph.

        # Skip dungeon-entrance-only warps (caveonly, catacombonly, forgeonly, gaolonly)
        # FogMod marks these as unused in crawl mode with req_backportal=true
        # (SpeedFog's standard config), so they don't create graph edges.
        # See reference/fogrando-src/Graph.cs:1069-1076
        if _DUNGEON_ONLY_TAGS & set(tags_lower):
            continue

        # Skip door fogs (Morgott barriers and similar magic doors)
        # These are pre-connected in FogMod's vanilla graph and cannot be redirected.
        # They connect internal areas (e.g., sewer_mohg -> sewer_preflame) and are
        # kept linked by FogMod. Attempting to use them as exit fogs causes
        # "Already matched" errors.
        if "door" in tags_lower:
            continue

        aside_area = fog.aside.area
        bside_area = fog.bside.area

        if not aside_area or not bside_area:
            continue

        # Check if each side depends on other zones being reached.
        # Cross-zone Cond (e.g., "OR altus outskirts gelmir") means the gate
        # is controlled by vanilla activation events we can't guarantee.
        # Exclude such sides to prevent softlocks (e.g., Redmane sending gate
        # disabled when festival conditions aren't met).
        # Self-referencing conds (area == cond) are drops, NOT cross-zone.
        aside_cond_ok = not has_cross_zone_cond(fog.aside, KEY_ITEMS)
        bside_cond_ok = not has_cross_zone_cond(fog.bside, KEY_ITEMS)

        # Minorwarp: transporter chests/sending gates (no AEG099 fog model).
        # Tag can appear at fog level OR on ASide/BSide — both mean one-way:
        #   ASide = "using the chest" = source (exit only)
        #   BSide = "arriving" = destination (not added; FogMod handles internally)
        # With req_minorwarp enabled, FogMod marks these as core graph edges
        # (see reference/fogrando-src/Graph.cs:1159-1161).
        # Only ASide (exit) is added: BSide destinations cannot be used as
        # DAG connection entrances — FogMod handles arrival internally.
        is_minorwarp = (
            "minorwarp" in tags_lower
            or "minorwarp" in aside_tags_lower
            or "minorwarp" in bside_tags_lower
        )
        if is_minorwarp:
            if aside_cond_ok:
                zone_fogs[aside_area].exit_fogs.append(fog)
            continue

        # Backportals become selfwarps in the boss room only
        # With req_backportal=true, BSide.Area = ASide.Area
        if "backportal" in tags_lower:
            # Selfwarp: only add to ASide (the boss room)
            if aside_cond_ok:
                zone_fogs[aside_area].entry_fogs.append(fog)
                zone_fogs[aside_area].exit_fogs.append(fog)
            continue

        # Return warps are one-way post-boss returns (ASide=boss area, BSide=return dest)
        # These are return mechanisms, not fog gates for random connections
        # Example: 34142852 (Fell Twins return) ASide=leyndell_tower_boss -> BSide=leyndell_tower
        # Treated like 'unique' warps: exit from ASide only, no entry anywhere
        if "return" in tags_lower and "returnpair" not in tags_lower:
            if aside_cond_ok:
                zone_fogs[aside_area].exit_fogs.append(fog)
            continue

        # Returnpair warps are the forward half of return/returnpair pairs.
        # FogMod creates: ASide → To edge (exit), BSide → From edge (entrance only).
        # Example: 34142851 ASide=leyndell_tower -> BSide=leyndell_tower_boss
        # BSide is NOT a To edge in FogMod, so it cannot be used as an exit.
        if "returnpair" in tags_lower:
            if aside_cond_ok:
                zone_fogs[aside_area].exit_fogs.append(fog)
            if bside_cond_ok:
                zone_fogs[bside_area].entry_fogs.append(fog)
            continue

        if fog.is_unique:
            # Unique fogs are one-way warps (sending gates, abductors, etc.)
            # ASide is exit only - FogMod can redirect where the warp sends you
            # BSide is an entry_fog when its condition is met — zones that
            # shouldn't appear (e.g., underground) are filtered downstream
            #
            # In crawl mode, FogMod marks unique warps as unused when exactly
            # one side is core and the other is non-core (Graph.cs:1251-1271).
            # e.g., Entrance 12052020 (snowfield→mohgwyn): ASide has tag "open"
            # → non-core in crawl mode → entire entrance marked unused+remove.
            # We must skip these to avoid generating connections to non-existent
            # edges in FogMod's graph.
            if not is_warp_edge_active(fog):
                # opensplit override: keep the core side as an edge, drop the
                # non-core side. Mirrors FogMod's opensplit branch
                # (Graph.cs:1257-1266) which the C# wrapper applies at runtime.
                #
                # Note: this branch does not replicate the regular unique
                # branch's `baseonly` filter (lines below). `baseonly` warps
                # are non-physical "from anywhere" gates, while `opensplit`
                # is a crawl-mode side-selection mechanism — combining the
                # two on the same warp is improbable in practice. Add a
                # `not is_baseonly` guard here if this assumption changes.
                if fog.name in opensplit_warp_ids:
                    aside_core = _is_side_core(fog, fog.aside)
                    bside_core = _is_side_core(fog, fog.bside)
                    if aside_core and not bside_core:
                        if aside_cond_ok:
                            zone_fogs[aside_area].exit_fogs.append(fog)
                    elif bside_core and not aside_core:
                        if bside_cond_ok:
                            zone_fogs[bside_area].entry_fogs.append(fog)
                continue
            # baseonly warps (e.g., Pureblood Knight's Medal) are special
            # progression items usable "from anywhere" — not physical gates.
            # Only add BSide (entry into destination) for DAG connections,
            # not ASide (would create a non-physical exit from ASide zone).
            is_baseonly = "baseonly" in tags_lower
            if aside_cond_ok and not is_baseonly:
                zone_fogs[aside_area].exit_fogs.append(fog)
            if bside_cond_ok:
                zone_fogs[bside_area].entry_fogs.append(fog)
        elif fog.is_uniquegate:
            # Uniquegate: check if this pair was already processed
            zone_pair = fog.zone_pair
            if zone_pair in processed_uniquegate_pairs:
                continue  # Already added as part of the pair

            # Mark as processed and add as single bidirectional connection
            processed_uniquegate_pairs.add(zone_pair)

            # Use the first fog of the pair as representative
            representative = uniquegate_by_zones[zone_pair][0]
            rep_aside_ok = not has_cross_zone_cond(representative.aside, KEY_ITEMS)
            rep_bside_ok = not has_cross_zone_cond(representative.bside, KEY_ITEMS)
            # Apply same Cond logic as bidirectional fogs
            if rep_aside_ok and not representative.aside.requires_own_zone():
                zone_fogs[aside_area].entry_fogs.append(representative)
            if rep_aside_ok:
                zone_fogs[aside_area].exit_fogs.append(representative)
            if rep_bside_ok and not representative.bside.requires_own_zone():
                zone_fogs[bside_area].entry_fogs.append(representative)
            if rep_bside_ok:
                zone_fogs[bside_area].exit_fogs.append(representative)
        else:
            # Bidirectional: both sides are entry + exit
            # EXCEPT when a side has Cond that requires its own zone (e.g., drops)
            # or a zone-based Cond we can't guarantee (e.g., festival conditions)
            #
            # Example: AEG099_002_9000 (volcano_town -> volcano_abductors)
            #   ASide: Area=volcano_town, Cond=volcano_town
            #   -> You must already be in volcano_town to use ASide (it's a drop)
            #   -> This fog is NOT a valid entry into volcano_town from outside
            #   -> But it IS still an exit from volcano_town (you can drop down)
            if aside_cond_ok and not fog.aside.requires_own_zone():
                zone_fogs[aside_area].entry_fogs.append(fog)
            if aside_cond_ok:
                zone_fogs[aside_area].exit_fogs.append(fog)

            if bside_cond_ok and not fog.bside.requires_own_zone():
                zone_fogs[bside_area].entry_fogs.append(fog)
            if bside_cond_ok:
                zone_fogs[bside_area].exit_fogs.append(fog)

    return dict(zone_fogs)


# =============================================================================
# Cluster Generation
# =============================================================================


def generate_clusters(
    zones: set[str],
    world_graph: WorldGraph,
) -> list[Cluster]:
    """
    Generate all possible clusters using flood-fill.

    For each zone, compute all reachable zones and create a cluster.
    Deduplicate by cluster zones.
    """
    seen_clusters: set[frozenset[str]] = set()
    clusters: list[Cluster] = []

    for zone in sorted(zones):  # Sort for determinism
        reachable = world_graph.get_reachable(zone)
        cluster_zones = frozenset({zone} | reachable)

        if cluster_zones not in seen_clusters:
            seen_clusters.add(cluster_zones)
            clusters.append(Cluster(zones=cluster_zones))

    return clusters


def apply_cluster_merges(
    clusters: list[Cluster],
    metadata: dict,
    zone_fogs: dict[str, ZoneFogs] | None = None,
) -> list[Cluster]:
    """
    Merge clusters based on merge_into declarations in zone metadata.

    When a zone has merge_into = "target_zone", the cluster containing that zone
    is absorbed into the cluster containing the target zone. This is used for
    trivial antechamber zones (e.g. caelid_preradahn → caelid_radahn) where the
    internal fog gate should remain vanilla.

    Must be called AFTER generate_clusters() and BEFORE compute_cluster_fogs(),
    so that internal fog gates between merged zones are correctly classified.
    """
    zones_meta = metadata.get("zones", {})

    # Collect merge declarations: source_zone → target_zone
    merges: dict[str, str] = {}
    for zone_name, zm in zones_meta.items():
        if isinstance(zm, dict) and "merge_into" in zm:
            merges[zone_name] = zm["merge_into"]

    if not merges:
        return clusters

    # Build zone → cluster index
    zone_to_cluster: dict[str, Cluster] = {}
    for cluster in clusters:
        for zone in cluster.zones:
            zone_to_cluster[zone] = cluster

    # Apply merges
    consumed: set[int] = set()  # id() of clusters absorbed into others
    for source_zone, target_zone in merges.items():
        if target_zone not in zone_to_cluster:
            print(
                f"  Warning: merge_into target '{target_zone}' not found, skipping",
                file=sys.stderr,
            )
            continue

        target_cluster = zone_to_cluster[target_zone]

        if id(target_cluster) in consumed:
            print(
                f"  Warning: merge target '{target_zone}' is in a cluster already consumed "
                f"by another merge — check for conflicting merge_into declarations",
                file=sys.stderr,
            )
            continue

        # Find all clusters containing the source zone (may be multiple due to flood-fill)
        source_clusters = [
            c
            for c in clusters
            if source_zone in c.zones
            and id(c) != id(target_cluster)
            and id(c) not in consumed
        ]

        for source_cluster in source_clusters:
            # Union zones into target. Existing target zones already point to
            # target_cluster via object identity, so only source zones need updating.
            target_cluster.zones = frozenset(
                target_cluster.zones | source_cluster.zones
            )
            consumed.add(id(source_cluster))

            # Update zone→cluster index for merged zones
            for zone in source_cluster.zones:
                zone_to_cluster[zone] = target_cluster

            print(
                f"  Merged cluster ({', '.join(sorted(source_cluster.zones))}) "
                f"into ({', '.join(sorted(target_cluster.zones))})"
            )

    # Remove fogs between merged zones from zone_fogs so that
    # compute_cluster_fogs() treats them as internal (not entry/exit).
    # This only affects newly merged zone pairs, not pre-existing multi-zone clusters.
    if zone_fogs is not None:
        for _source_zone, target_zone in merges.items():
            target_cluster = zone_to_cluster.get(target_zone)
            if target_cluster is None:
                continue
            merged_zones = target_cluster.zones
            for zone in merged_zones:
                if zone not in zone_fogs:
                    continue
                zf = zone_fogs[zone]
                zf.entry_fogs = [
                    f
                    for f in zf.entry_fogs
                    if not (
                        f.aside.area in merged_zones and f.bside.area in merged_zones
                    )
                ]
                zf.exit_fogs = [
                    f
                    for f in zf.exit_fogs
                    if not (
                        f.aside.area in merged_zones and f.bside.area in merged_zones
                    )
                ]

    # Return clusters excluding consumed ones
    return [c for c in clusters if id(c) not in consumed]


def compute_cluster_fogs(
    cluster: Cluster,
    world_graph: WorldGraph,
    zone_fogs: dict[str, ZoneFogs],
    opensplit_warp_ids: set[str] | None = None,
) -> None:
    """
    Compute entry_fogs and exit_fogs for a cluster.

    Entry zones: zones without unidirectional incoming edges from other cluster zones
    entry_fogs: union of entry_fogs from entry zones
    exit_fogs: union of exit_fogs from all zones

    opensplit_warp_ids: warp Names treated as opensplit (see classify_fogs).
        ``is_warp_edge_active`` still returns False for these warps (one side
        is non-core), but FogMod will keep an edge for the core side under
        opensplit, so we must not mark them as ``unique`` for pruning.
    """
    opensplit_warp_ids = opensplit_warp_ids or set()
    # Find entry zones (no unidirectional incoming edge from cluster)
    entry_zones = set(cluster.zones)

    for zone in cluster.zones:
        for other_zone in cluster.zones:
            if other_zone != zone:
                if world_graph.has_unidirectional_edge(other_zone, zone):
                    entry_zones.discard(zone)
                    break

    # Collect entry fogs from entry zones
    # Use (fog_id, zone) pairs to allow same fog from different zones (different sides)
    seen_entries: set[tuple[int, str]] = set()
    cluster.entry_fogs = []

    for zone in sorted(entry_zones):
        if zone not in zone_fogs:
            continue
        for fog in zone_fogs[zone].entry_fogs:
            key = (fog.fog_id, zone)
            if key not in seen_entries:
                seen_entries.add(key)
                entry = {
                    "fog_id": str(fog.name),  # Always string for consistency
                    "zone": zone,
                }
                # Side text: use the text from the side matching this zone
                side_text = ""
                if fog.aside.area == zone and fog.aside.text:
                    side_text = fog.aside.text
                elif fog.bside.area == zone and fog.bside.text:
                    side_text = fog.bside.text
                if side_text:
                    entry["side_text"] = side_text
                if fog.text:
                    entry["text"] = fog.text
                # Propagate "main" tag from the side entering this zone
                if fog.bside.area == zone and "main" in (
                    t.lower() for t in fog.bside.tags
                ):
                    entry["main"] = True
                elif fog.aside.area == zone and "main" in (
                    t.lower() for t in fog.aside.tags
                ):
                    entry["main"] = True
                cluster.entry_fogs.append(entry)

    # Prune zones unreachable from entry fog zones
    entry_fog_zones = {f["zone"] for f in cluster.entry_fogs}
    if entry_fog_zones:
        reachable = world_graph.get_reachable_within(entry_fog_zones, cluster.zones)
        if reachable < cluster.zones:
            cluster.zones = frozenset(reachable)

    # Identify entry zones that become unreachable after one-way traversal.
    # E.g. preboss zone with a dropdown to boss: once you drop, you can't
    # go back.  Used by filter_and_enrich to prune exit fogs for boss_arena.
    # Intersect with pruned zones in case some entry zones were removed
    remaining_entry = entry_zones & set(cluster.zones)
    deep_zones = set(cluster.zones) - remaining_entry
    if deep_zones:
        exit_reachable = world_graph.get_reachable_within(deep_zones, cluster.zones)
        cluster.oneway_entry_zones = frozenset(remaining_entry - exit_reachable)

    # Collect exit fogs from all zones
    # Use (fog_id, zone) pairs - same fog in different zones = different sides of the gate
    seen_exits: set[tuple[int, str]] = set()
    cluster.exit_fogs = []

    for zone in sorted(cluster.zones):
        if zone not in zone_fogs:
            continue
        for fog in zone_fogs[zone].exit_fogs:
            key = (fog.fog_id, zone)
            if key not in seen_exits:
                seen_exits.add(key)
                fog_entry = {
                    "fog_id": str(fog.name),  # Always string for consistency
                    "zone": zone,
                }
                # Side text: use the text from the side matching this zone
                side_text = ""
                if fog.aside.area == zone and fog.aside.text:
                    side_text = fog.aside.text
                elif fog.bside.area == zone and fog.bside.text:
                    side_text = fog.bside.text
                if side_text:
                    fog_entry["side_text"] = side_text
                if fog.text:
                    fog_entry["text"] = fog.text
                if fog.is_unique:
                    if (
                        not is_warp_edge_active(fog)
                        and fog.name not in opensplit_warp_ids
                    ):
                        # Disabled: FogMod won't create an edge for this warp.
                        # Opensplit-overridden warps are intentionally excluded:
                        # FogMod keeps an edge for their core side, so they are
                        # genuinely usable despite is_warp_edge_active=False.
                        fog_entry["unique"] = True
                    # Always preserve location for entity removal tracking
                    if fog.location is not None:
                        fog_entry["location"] = fog.location
                if fog.has_warp_bonfire and fog.aside.area == zone:
                    fog_entry["warp_bonfire"] = True
                cluster.exit_fogs.append(fog_entry)


# =============================================================================
# Filtering and Enrichment
# =============================================================================


def should_exclude_area(
    area: AreaData, exclude_dlc: bool, exclude_overworld: bool
) -> bool:
    """Check if an area should be excluded from cluster generation."""
    tags_lower = {t.lower() for t in area.tags}

    # Check exclude tags
    if tags_lower & EXCLUDE_TAGS:
        return True

    # Check DLC
    if exclude_dlc and (tags_lower & DLC_TAGS):
        return True

    # Check overworld. Zones additionally tagged `crawlclosed` (currently the
    # Rauh ruins) are bounded by fog gates and behave like closed dungeons, so
    # we keep them even when overworld is excluded.
    if (
        exclude_overworld
        and OVERWORLD_TAG in tags_lower
        and CRAWLCLOSED_TAG not in tags_lower
    ):
        return True

    # Check excluded zone prefixes (e.g., ashen Leyndell uses alternative fog gates)
    for prefix in EXCLUDE_ZONE_PREFIXES:
        if area.name.startswith(prefix):
            return True

    return False


def get_major_zones(
    entrances: list[FogData],
    warps: list[FogData],
) -> set[str]:
    """
    Get zones connected to fog gates with the 'major' tag.

    These are significant boss fights (Godrick, Margit, Radahn, etc.).
    """
    major_zones: set[str] = set()

    for fog in entrances + warps:
        if fog.is_major:
            if fog.aside.area:
                major_zones.add(fog.aside.area)
            if fog.bside.area:
                major_zones.add(fog.bside.area)

    return major_zones


def get_fortress_zones(
    warps: list[FogData],
    entrances: list[FogData] | None = None,
) -> set[str]:
    """
    Get zones with 'fortressonly legacy' fogs.

    These are mini-fortresses that should be treated as legacy dungeons:
    - Caria Manor (liurnia_manor)
    - Shaded Castle (altus_shaded)
    - Castle Redmane (caelid_redmane)
    - Castle Sol (mountaintops_sol)
    - Castle Morne (peninsula_morne)
    """
    fortress_zones: set[str] = set()

    fogs: list[FogData] = list(warps)
    if entrances:
        fogs.extend(entrances)

    for fog in fogs:
        tags_lower = [t.lower() for t in fog.tags]
        if "fortressonly" in tags_lower and "legacy" in tags_lower:
            if fog.aside.area:
                fortress_zones.add(fog.aside.area)
            if fog.bside.area:
                fortress_zones.add(fog.bside.area)

    return fortress_zones


def get_evergaol_zones(
    entrances: list[FogData],
    warps: list[FogData],
) -> set[str]:
    """
    Get zones connected by fogs with 'evergaol' tag.

    Evergaols are isolated arenas with special warp mechanics:
    - Entry and exit are separate unpaired warps
    - The exit warp has ReturnWarp pointing to the entry
    - They can't be properly integrated into the fog gate graph

    We propagate the 'evergaol' tag from warps to their connected zones
    to ensure all evergaol zones are excluded from cluster generation.
    """
    evergaol_zones: set[str] = set()

    for fog in entrances + warps:
        tags_lower = [t.lower() for t in fog.tags]
        if "evergaol" in tags_lower:
            if fog.aside.area:
                evergaol_zones.add(fog.aside.area)
            if fog.bside.area:
                evergaol_zones.add(fog.bside.area)

    return evergaol_zones


def get_zone_type(
    area: AreaData,
    major_zones: set[str] | None = None,
    fortress_zones: set[str] | None = None,
) -> str:
    """
    Derive zone type from area data.

    Returns one of these types:
    - "start": Starting zone (chapel_start)
    - "final_boss": End zone (leyndell_erdtree, leyndell2_erdtree)
    - "major_boss": Boss arena with major fog gate (Godrick, Margit, etc.)
    - "boss_arena": Boss arena without major fog gate (evergaols, minidungeon bosses)
    - "legacy_dungeon": Large dungeons (Stormveil, Academy, mini-fortresses)
    - "mini_dungeon": Catacombs, caves, tunnels, gaols
    - "underground": Underground areas (Siofra, Ainsel, Deeproot, Mohgwyn) - filtered out
    - "other": Unclassified (divine towers, overworld tiles, colosseums)
    """
    if major_zones is None:
        major_zones = set()
    if fortress_zones is None:
        fortress_zones = set()

    tags_lower = {t.lower() for t in area.tags}
    name_lower = area.name.lower()

    # Special zones
    if "start" in tags_lower or name_lower == "chapel_start":
        return "start"

    if name_lower in ("leyndell_erdtree", "leyndell2_erdtree"):
        return "final_boss"

    # Boss zones (have BossTrigger in fog.txt)
    if area.has_boss:
        if area.name in major_zones:
            return "major_boss"
        return "boss_arena"

    # Trivial zones are pass-through areas, not significant dungeons
    # Check after special zones (start, final_boss, boss_arena) but before map-based classification
    if "trivial" in tags_lower:
        return "other"

    # Mini-fortresses (Caria Manor, Shaded Castle, Castle Redmane, Castle Sol)
    if area.name in fortress_zones:
        return "legacy_dungeon"

    if not area.maps:
        return "other"  # No maps = unknown

    primary_map = area.maps[0]

    # Legacy dungeon map prefixes (m10=Stormveil, m11=Academy, etc.)
    legacy_prefixes = ["m10_", "m11_", "m13_", "m14_", "m15_", "m16_"]
    if any(primary_map.startswith(p) for p in legacy_prefixes):
        return "legacy_dungeon"

    # Underground areas (m12): Siofra, Ainsel, Deeproot, Mohgwyn, Lake of Rot
    if primary_map.startswith("m12"):
        return "underground"

    # Mini-dungeons: catacombs, caves, tunnels, gaols, sewers
    # m30=catacombs, m31=caves, m32=tunnels, m35=sewers, m39=gaols
    mini_dungeon_prefixes = ["m30", "m31", "m32", "m35", "m39"]
    if any(primary_map.startswith(p) for p in mini_dungeon_prefixes):
        return "mini_dungeon"

    # Check minidungeon tag as fallback
    if "minidungeon" in tags_lower:
        return "mini_dungeon"

    # Everything else: divine towers (m34), colosseums (m45), overworld tiles (m60), etc.
    return "other"


def load_metadata(path: Path | None) -> dict:
    """Load zone metadata from TOML file."""
    if path is None or not path.exists():
        return {
            "defaults": {
                "legacy_dungeon": 5,
                "mini_dungeon": 3,
                "major_boss": 4,
                "boss_arena": 2,
                "underground": 6,
                "start": 1,
                "final_boss": 4,
                "other": 2,
            },
            "zones": {},
        }

    with open(path, "rb") as f:
        return tomllib.load(f)


def load_map_splits(path: Path | None) -> dict[str, Any]:
    """Load the synthetic zones/fogs supplement (map_splits.toml).

    [[barriers]] are loaded for validation only: a barrier is a grey wall
    with no DAG role, which only the C# MapSplitsInjector places, so
    inject_map_splits checks its keys and injects nothing for it.
    Missing file -> empty supplement (the mechanism is optional).
    """
    sections = ("zones", "fogs", "barriers", "arrivals", "waygates")
    if path is None or not path.exists():
        return {key: [] for key in sections}
    with open(path, "rb") as f:
        data = tomllib.load(f)
    return {key: data.get(key, []) for key in sections}


def _require_str(
    entry: dict[str, Any], key: str, kind: str, name: str, path: str | None = None
) -> None:
    """Require entry[key] to be a non-empty string, mirroring C#'s
    MapSplitsLoader.RequireString (writer/FogModWrapper.Core/MapSplitsLoader.cs),
    which also rejects missing, non-string, and empty-string values alike."""
    value = entry.get(key)
    if not isinstance(value, str) or not value:
        label = f"{path}.{key}" if path else key
        raise ValueError(f"map_splits: [[{kind}]] '{name}' missing '{label}'")


def _require_entity_id(
    entry: dict[str, Any], kind: str, name: str, key: str = "id"
) -> None:
    """Require a positive int32, mirroring C#'s MapSplitsLoader."""
    value = entry.get(key)
    if (
        not isinstance(value, int)
        or isinstance(value, bool)
        or not 0 < value <= 2**31 - 1
    ):
        raise ValueError(
            f"map_splits: [[{kind}]] '{name}' needs a positive integer '{key}'"
        )


# One coordinate of an arrival's spawn, as C#'s float.TryParse
# (NumberStyles.Float, invariant culture) reads it: ASCII digits only, unlike
# Python's float(), which also takes "1_0", "inf" or non-ASCII digits.
_SPAWN_NUMBER = re.compile(r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?", re.ASCII)
# Largest decimal .NET still parses to a finite float32 (it rounds to MaxValue).
_FLOAT32_LIMIT = 3.4028235e38


def _parse_spawn(text: str) -> list[float] | None:
    """The four numbers of an arrival's 'spawn' ("X Y Z yaw", split on single
    spaces like C#'s MapSplitsLoader), or None when C# would refuse it."""
    tokens = text.split(" ")
    if len(tokens) != 4 or not all(_SPAWN_NUMBER.fullmatch(t) for t in tokens):
        return None
    values = [float(t) for t in tokens]
    if not all(abs(v) <= _FLOAT32_LIMIT for v in values):
        return None
    return values


def _entry_label(entry: dict[str, Any], key: str) -> str:
    """The entry's identifying string for error messages, '<unnamed>' when
    the key is missing or malformed (its own check reports that)."""
    value = entry.get(key)
    return value if isinstance(value, str) and value else "<unnamed>"


# FogRando's grey boundary-wall models, mirroring C#'s
# MapSplitsLoader.GreyFogModels: a [[barriers]] entry must use one of them.
_GREY_FOG_MODELS = frozenset({"AEG099_230", "AEG099_231", "AEG099_232"})


def _require_str_list(entry: dict[str, Any], key: str, kind: str, name: str) -> None:
    """Optional list-of-strings field, mirroring C#'s ReadStringList: absent
    is fine (defaults to empty), present-but-wrong-shape is an error."""
    if key not in entry:
        return
    value = entry[key]
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise ValueError(
            f"map_splits: [[{kind}]] '{name}' '{key}' must be a list of strings"
        )


# Side-role grant booleans (see apply_map_splits_side_roles): each side only
# accepts the key that role-grants it something. 'aside' is exit-only by
# default, so 'entry' grants it an extra role; 'bside' is entry-only by
# default, so 'exit' grants it an extra role. The opposite key on either side
# would silently do nothing (apply_map_splits_side_roles never reads it), so
# _require_side rejects it instead of accepting a no-op typo.
_SIDE_ROLE_KEY = {"aside": "entry", "bside": "exit"}


def _require_side(fog: dict[str, Any], key: str, name: str) -> None:
    """Require fog[key] ("aside"/"bside") to be a table with 'area'/'text'.

    Also validates the side's role-grant boolean (see
    apply_map_splits_side_roles and _SIDE_ROLE_KEY above): present-but-wrong-
    type is an error, as is the *other* side's role key showing up here
    (would silently no-op); absent is fine (defaults unchanged).
    """
    side = fog.get(key)
    if not isinstance(side, dict):
        raise ValueError(f"map_splits: [[fogs]] '{name}' missing '{key}' table")
    for sub_key in ("area", "text"):
        _require_str(side, sub_key, "fogs", name, path=key)

    valid_role_key = _SIDE_ROLE_KEY[key]
    other_role_key = "exit" if valid_role_key == "entry" else "entry"
    if other_role_key in side:
        raise ValueError(
            f"map_splits: [[fogs]] '{name}' '{key}.{other_role_key}' is not "
            f"applicable ('{other_role_key}' only grants a role on the other "
            f"side); did you mean '{key}.{valid_role_key}'?"
        )
    if valid_role_key in side and not isinstance(side[valid_role_key], bool):
        raise ValueError(
            f"map_splits: [[fogs]] '{name}' '{key}.{valid_role_key}' must be a boolean"
        )


def _validate_map_splits(splits: dict[str, Any]) -> None:
    """Validate map_splits.toml entries before injection.

    Mirrors the required-key checks in C#'s MapSplitsLoader.Parse (used by
    MapSplitsInjector, see writer/FogModWrapper.Core/MapSplitsLoader.cs), so a
    malformed supplement fails at cluster-gen time with a ValueError naming
    the offending entry and key, rather than a raw KeyError here or a
    separately-worded C# InvalidDataException at seed-build time:

    - zones: 'name', 'map', 'display_name', 'split_from' are required
      non-empty strings; 'cols'/'tags'/'drops_to'/'enemies'/'additional_maps' are optional
      lists of strings. 'drops_to' is Python-only (world-graph drop edges
      for cluster-gen); 'enemies' entries must be entity names, plain
      (cNNNN_NNNN, source area = split_from) or area-qualified
      (area:cNNNN_NNNN, for enemies FogRando attributed to an overlapping
      area), with an optional map prefix for EnemyLoc reassignment. An
      'open_fog' is the entity id of an existing open ASide to take over.
    - fogs: 'name', 'map', 'id' (int), 'text', 'make_from' are required;
      'aside'/'bside' are tables with required 'area' and 'text', plus one
      optional role-grant boolean each (see apply_map_splits_side_roles and
      _SIDE_ROLE_KEY): 'aside.entry' / 'bside.exit'. If present, it must be
      bool; the *other* side's key (e.g. 'aside.exit') is rejected outright
      rather than silently ignored. The optional 'exit_only' boolean (Python
      only) drops the bside's default entry role. 'sfx' (the gate's mist) is
      C#-only, not checked here: MapSplitsLoader refuses a bad one at seed
      build and in dotnet test.
    - barriers: 'name', 'map', 'make_from' are required non-empty strings,
      'make_from' must use a grey fog model, 'id' a positive int32.
    - arrivals: 'zone', 'text', 'side_text', 'spawn', 'exit_warp' are
      required non-empty strings, 'spawn' holds four finite numbers
      (X Y Z yaw), 'id' is a positive int32. The 'zone' and 'exit_warp'
      references are resolved (and refused) by inject_map_splits.
    - waygates: 'zone', 'map', 'text', 'make_from', 'exit_text',
      'arrival_text' are required strings, with a positive int32 'id'.
    """
    for zone in splits.get("zones", []):
        name = _entry_label(zone, "name")
        for key in ("name", "map", "display_name", "split_from"):
            _require_str(zone, key, "zones", name)
        _require_str_list(zone, "cols", "zones", name)
        _require_str_list(zone, "tags", "zones", name)
        _require_str_list(zone, "drops_to", "zones", name)
        _require_str_list(zone, "enemies", "zones", name)
        _require_str_list(zone, "additional_maps", "zones", name)
        if "open_fog" in zone:
            _require_entity_id(zone, "zones", name, "open_fog")
        for enemy in zone.get("enemies", []):
            tile, separator, entity = enemy.rpartition("/")
            if not re.fullmatch(r"(?:[a-z0-9_]+:)?c\d{4}_\d{4}", entity):
                raise ValueError(
                    f"map_splits: [[zones]] '{name}' 'enemies' entry '{enemy}' "
                    f"is not an entity name (expected cNNNN_NNNN or "
                    f"area:cNNNN_NNNN with an optional map/ prefix)"
                )
            if separator and tile not in [
                zone["map"],
                *zone.get("additional_maps", []),
            ]:
                raise ValueError(
                    f"map_splits: enemy '{enemy}' is outside the maps for '{name}'"
                )

    for fog in splits.get("fogs", []):
        name = _entry_label(fog, "name")
        for key in ("name", "map", "text", "make_from"):
            _require_str(fog, key, "fogs", name)
        if "exit_only" in fog and not isinstance(fog["exit_only"], bool):
            raise ValueError(
                f"map_splits: [[fogs]] '{name}' 'exit_only' must be a boolean"
            )
        fog_id = fog.get("id")
        if not isinstance(fog_id, int) or isinstance(fog_id, bool):
            raise ValueError(f"map_splits: [[fogs]] '{name}' missing integer 'id'")
        _require_side(fog, "aside", name)
        _require_side(fog, "bside", name)

    for barrier in splits.get("barriers", []):
        name = _entry_label(barrier, "name")
        for key in ("name", "map", "make_from"):
            _require_str(barrier, key, "barriers", name)
        model = barrier["make_from"].split(" ")[0]
        if model not in _GREY_FOG_MODELS:
            raise ValueError(
                f"map_splits: [[barriers]] '{name}' must use a grey fog model "
                f"({', '.join(sorted(_GREY_FOG_MODELS))}), not {model}"
            )
        _require_entity_id(barrier, "barriers", name)

    for arrival in splits.get("arrivals", []):
        name = _entry_label(arrival, "zone")
        for key in ("zone", "text", "side_text", "spawn", "exit_warp"):
            _require_str(arrival, key, "arrivals", name)
        if _parse_spawn(arrival["spawn"]) is None:
            raise ValueError(
                f"map_splits: [[arrivals]] '{name}' 'spawn' must be four numbers (X Y Z yaw)"
            )
        _require_entity_id(arrival, "arrivals", name)

    for waygate in splits.get("waygates", []):
        name = _entry_label(waygate, "zone")
        for key in ("zone", "map", "text", "make_from", "exit_text", "arrival_text"):
            _require_str(waygate, key, "waygates", name)
        tokens = waygate["make_from"].split(" ", 2)
        if (
            len(tokens) != 3
            or tokens[0] != "AEG099_510"
            or not tokens[1]
            or _parse_spawn(tokens[2]) is None
        ):
            raise ValueError(
                f"map_splits: waygate for '{name}' needs 'make_from' in AEG099_510 donor X Y Z yaw format"
            )
        _require_entity_id(waygate, "waygates", name)


def inject_map_splits(parsed: dict[str, Any], splits: dict[str, Any]) -> None:
    """Inject synthetic zones and fog gates into parsed fog.txt structures.

    Validates required keys first (see `_validate_map_splits`), mirroring the
    checks C#'s MapSplitsLoader performs when parsing the same file, so a
    malformed supplement fails here instead of at every seed build.

    Zones become AreaData entries (clusters, zone_maps, display names follow).
    A zone's optional 'drops_to' list becomes world-graph drop connections
    (WorldConnection tagged "drop") to the listed target zones, so
    build_world_graph()/generate_clusters() flood-fill the same
    academy-style overlap as a physical one-way drop in fog.txt: a cluster
    with just the target zone, and a cluster merging the synthetic zone with
    the target (mutually exclusive per run). This is a Python-only,
    cluster-gen-time mechanism; FogMod's writer never sees it (world links
    only affect clustering, not the fog gates it compiles).
    Fogs become one-way FogData entries tagged "unique" (ASide exit only,
    BSide entry only), mirroring the C# MapSplitsInjector which adds the same
    gates to FogMod's AnnotationData (docs/map-splits.md). A fog's optional
    side-role keys ('aside.entry' / 'bside.exit' / 'exit_only') do NOT
    change that default here; they are applied afterward by
    apply_map_splits_side_roles, once classify_fogs() has built its
    zone_fogs mapping.
    Arrivals become a "unique opensplit" warp whose ASide is the split zone's
    source area (tagged "open", so only the BSide arrival is core) and whose
    BSide is the split zone; the existing unique warp named by 'exit_warp'
    then has its open source moved into the split zone (tag and overworld
    condition dropped), mirroring MapSplitsInjector. Zones with 'open_fog'
    similarly take over an existing fog's open ASide. Waygates are selfwarps
    whose arrival and departure both belong to the same zone.
    Barriers have no DAG role.

    Collision guard: the C# side scopes the Name collision check to the fog's
    map (Entrance.Area == fog.Map), since the same asset-derived Name (e.g.
    "AEG099_002_9100") is reused across dozens of unrelated maps in fog.txt.
    Python's parsed FogData has no map field on entrances (only ASide/BSide
    zone names), so the map is approximated here by the pair of zones a fog
    connects: a same-named fog.txt gate is a collision only if it shares a
    zone with either side of the synthetic fog. Like the C# side (which
    rechecks against its own growing Entrances list), each injected synthetic
    fog is registered into the lookup immediately so later fogs in the same
    splits["fogs"] list are checked against earlier ones too.
    """
    _validate_map_splits(splits)

    for zone in splits["zones"]:
        name = zone["name"]
        if name in parsed["areas"]:
            raise ValueError(f"map_splits: zone '{name}' already exists in fog.txt")
        maps = [zone["map"], *zone.get("additional_maps", [])]
        parsed["areas"][name] = AreaData(
            name=name,
            text=zone["display_name"],
            maps=maps,
            tags=list(zone.get("tags", [])),
            to_connections=[
                WorldConnection(target_area=t, text="dropping down", tags=["drop"])
                for t in zone.get("drops_to", [])
            ],
        )
        if "open_fog" in zone:
            sources = [
                f
                for f in parsed["entrances"]
                if f.fog_id == zone["open_fog"]
                and f.map_id in maps
                and f.aside.area == zone["split_from"]
                and "open" in f.aside.tags
            ]
            if len(sources) != 1:
                raise ValueError(
                    f"map_splits: expected fog {zone['open_fog']} with an open "
                    f"ASide in '{zone['split_from']}' for '{name}'"
                )
            source = sources[0].aside
            source.area = name
            source.tags.remove("open")
            source.cond = None

    existing_by_name: dict[str, list[FogData]] = {}
    for f in parsed["entrances"] + parsed["warps"]:
        existing_by_name.setdefault(f.name, []).append(f)

    for fog in splits["fogs"]:
        new_areas = {fog["aside"]["area"], fog["bside"]["area"]}
        for existing in existing_by_name.get(fog["name"], []):
            if {existing.aside.area, existing.bside.area} & new_areas:
                raise ValueError(
                    f"map_splits: fog '{fog['name']}' already exists in fog.txt "
                    f"with overlapping areas"
                )
        injected = FogData(
            name=fog["name"],
            fog_id=fog["id"],
            aside=FogSide(area=fog["aside"]["area"], text=fog["aside"]["text"]),
            bside=FogSide(area=fog["bside"]["area"], text=fog["bside"]["text"]),
            text=fog.get("text", ""),
            tags=["unique"],
        )
        parsed["entrances"].append(injected)
        existing_by_name.setdefault(injected.name, []).append(injected)

    split_zones = {zone["name"]: zone for zone in splits["zones"]}
    for arrival in splits.get("arrivals", []):
        zone_name = arrival["zone"]
        zone = split_zones.get(zone_name)
        if zone is None:
            raise ValueError(
                f"map_splits: [[arrivals]] '{zone_name}' is not a [[zones]] entry"
            )
        name = str(arrival["id"])
        if name in existing_by_name:
            raise ValueError(
                f"map_splits: [[arrivals]] '{zone_name}' id {name} already exists"
            )
        exit_name = arrival["exit_warp"]
        exits = [
            fog
            for fog in parsed["warps"]
            if fog.name == exit_name
            and fog.aside.area == zone["split_from"]
            and fog.is_unique
            and "open" in fog.aside.tags
        ]
        if len(exits) != 1:
            raise ValueError(
                f"map_splits: [[arrivals]] '{zone_name}' needs exactly one unique "
                f"warp '{exit_name}' with an open source in '{zone['split_from']}', "
                f"found {len(exits)}"
            )

        injected = FogData(
            name=name,
            fog_id=arrival["id"],
            aside=FogSide(area=zone["split_from"], text="", tags=["open"]),
            bside=FogSide(area=zone_name, text=arrival["side_text"]),
            text=arrival["text"],
            tags=["unique", "opensplit"],
        )
        parsed["warps"].append(injected)
        existing_by_name[name] = [injected]
        exits[0].aside.area = zone_name
        exits[0].aside.tags.remove("open")
        # The split owns the source, so drop the old overworld condition.
        exits[0].aside.cond = None

    for waygate in splits.get("waygates", []):
        zone_name = waygate["zone"]
        zone = split_zones.get(zone_name)
        if zone is None or waygate["map"] not in parsed["areas"][zone_name].maps:
            raise ValueError(
                f"map_splits: waygate {waygate['id']} must be on a map of '{zone_name}'"
            )
        name = str(waygate["id"])
        if name in existing_by_name or any(
            fog.fog_id == waygate["id"] for fog in parsed["entrances"] + parsed["warps"]
        ):
            raise ValueError(f"map_splits: waygate '{name}' already exists")
        injected = FogData(
            name=name,
            fog_id=waygate["id"],
            aside=FogSide(area=zone_name, text=waygate["exit_text"]),
            bside=FogSide(area=zone_name, text=waygate["arrival_text"]),
            text=waygate["text"],
            tags=["fortressonly", "selfwarp", "legacy"],
            map_id=waygate["map"],
        )
        parsed["warps"].append(injected)
        existing_by_name[name] = [injected]


def _find_injected_fog(
    fogs_by_name: dict[str, list[FogData]],
    name: str,
    aside_area: str,
    bside_area: str,
) -> FogData | None:
    """Resolve a map_splits.toml fog spec back to its injected FogData.

    Matches on name + both side areas (not name alone): the same asset-derived
    Name is reused across unrelated maps in fog.txt (see inject_map_splits'
    collision guard), so name alone could pick the wrong fog.
    """
    for candidate in fogs_by_name.get(name, []):
        if candidate.aside.area == aside_area and candidate.bside.area == bside_area:
            return candidate
    return None


def apply_map_splits_side_roles(
    zone_fogs: dict[str, ZoneFogs],
    splits: dict[str, Any],
    fogs_by_name: dict[str, list[FogData]],
) -> None:
    """Grant extra entry/exit roles to map_splits synthetic fog sides, or
    drop the bside entry of an exit_only fog.

    classify_fogs() gives map_splits synthetic fogs (tags=["unique"]) strict
    one-way semantics: aside = exit only, bside = entry only. The side
    booleans do NOT change that default; they layer optional EXTRA roles on
    top, read from the fog's side tables in map_splits.toml:
      - aside.entry = true: aside ALSO becomes an entry of its area.
      - bside.exit = true: bside ALSO becomes an exit of its area.
    The fog-level 'exit_only = true' is the one key that removes a default
    role: the bside leaves its area's entry_fogs, so the gate serves as an
    exit only and opens no entrance into the far side (the Temple of Eiglay
    upper lift: a boss exit that adds no entrance to the Volcano Manor).

    The side booleans serve reverse routes through split zones (e.g. the
    merged Enir-Ilim cluster): the ascending path uses the default one-way
    roles, while the descending path needs an entry into the upper doorway
    and an exit out of the lower one, granted here without touching
    classify_fogs.

    Must run after classify_fogs(); mutates zone_fogs in place.

    Args:
        zone_fogs: classify_fogs() output.
        splits: parsed map_splits.toml supplement (from load_map_splits).
        fogs_by_name: fog Name -> injected FogData objects sharing that name,
            as appended by inject_map_splits into parsed["entrances"].
    """
    for fog in splits.get("fogs", []):
        aside = fog.get("aside", {})
        bside = fog.get("bside", {})
        wants_aside_entry = bool(aside.get("entry"))
        wants_bside_exit = bool(bside.get("exit"))
        exit_only = fog.get("exit_only", False)
        if not (wants_aside_entry or wants_bside_exit or exit_only):
            continue

        injected = _find_injected_fog(
            fogs_by_name, fog["name"], aside["area"], bside["area"]
        )
        if injected is None:
            continue

        if exit_only:
            destination = zone_fogs.get(bside["area"])
            if destination is not None and injected in destination.entry_fogs:
                destination.entry_fogs.remove(injected)
        if wants_aside_entry:
            entries = zone_fogs[aside["area"]].entry_fogs
            if injected not in entries:
                entries.append(injected)
        if wants_bside_exit:
            exits = zone_fogs[bside["area"]].exit_fogs
            if injected not in exits:
                exits.append(injected)


def extract_no_drop_to(metadata: dict[str, Any]) -> dict[str, set[str]]:
    """Per-zone world-connection cuts from zone_metadata.toml.

    [zones.<name>] no_drop_to = ["target", ...] removes the outgoing world
    connections <name> -> target before cluster flood-fill. Despite the "drop"
    in the name, it cuts ANY outgoing connection, not only literal drops
    (including Cond-gated walk-up links).
    """
    result: dict[str, set[str]] = {}
    for zone, zm in metadata.get("zones", {}).items():
        if isinstance(zm, dict) and zm.get("no_drop_to"):
            result[zone] = set(zm["no_drop_to"])
    return result


def extract_opensplit_warp_ids(metadata: dict) -> set[str]:
    """Extract the set of warp Names flagged ``opensplit = true`` in metadata.

    Reads the ``[warps."<name>"]`` section of zone_metadata.toml. The same
    list is consumed by FogModWrapper to tag the matching entrances with
    ``opensplit`` before FogMod's Graph.Construct runs.
    """
    warps = metadata.get("warps") or {}
    return {
        name
        for name, entry in warps.items()
        if isinstance(entry, dict) and entry.get("opensplit") is True
    }


# Scaling bands of a weight table, in speedfog's order
# (speedfog.boss_arena_constraints.WEIGHT_BANDS), and the zone types that
# may carry one: the fight of a major boss gets longer with scaling, each
# boss by its own factor.
WEIGHT_BANDS = ("early", "mid", "late")
BANDED_WEIGHT_TYPES = frozenset({"major_boss", "final_boss"})


def parse_band_weights(
    value: Any, where: str, zone_type: str
) -> tuple[float, float, float] | None:
    """A ``weight = {early, mid, late}`` table, or None for a plain number.

    ``where`` names the metadata entry in errors. Raises ValueError for a
    table on a type outside ``BANDED_WEIGHT_TYPES``, with missing or extra
    bands, or with a non-positive value.
    """
    if not isinstance(value, dict):
        return None
    if zone_type not in BANDED_WEIGHT_TYPES:
        raise ValueError(
            f"{where}: a per-band weight is only allowed on "
            f"{', '.join(sorted(BANDED_WEIGHT_TYPES))}, not on {zone_type}"
        )
    if set(value) != set(WEIGHT_BANDS):
        raise ValueError(
            f"{where}: weight bands must be exactly {', '.join(WEIGHT_BANDS)}, "
            f"got {', '.join(sorted(value)) or 'none'}"
        )
    bands = []
    for band in WEIGHT_BANDS:
        minutes = value[band]
        if isinstance(minutes, bool) or not isinstance(minutes, int | float):
            raise ValueError(f"{where}: weight.{band} must be a number")
        if minutes <= 0:
            raise ValueError(f"{where}: weight.{band} must be > 0, got {minutes}")
        bands.append(float(minutes))
    return (bands[0], bands[1], bands[2])


def get_zone_band_weights(
    zone: str,
    zone_type: str,
    metadata: dict,
) -> tuple[float, float, float] | None:
    """Per-band weights of a zone, None when its metadata weight is flat."""
    zone_meta = metadata.get("zones", {}).get(zone)
    if isinstance(zone_meta, dict) and "weight" in zone_meta:
        return parse_band_weights(zone_meta["weight"], f"[zones.{zone}]", zone_type)
    return None


def get_zone_weight(
    zone: str,
    zone_type: str,
    metadata: dict,
) -> float:
    """Get the flat weight for a zone from metadata.

    A zone with a per-band table has no flat weight: read it with
    ``get_zone_band_weights``.
    """
    # Check zone-specific override
    zones_meta = metadata.get("zones", {})
    if zone in zones_meta:
        zone_meta = zones_meta[zone]
        if isinstance(zone_meta, dict) and "weight" in zone_meta:
            return float(zone_meta["weight"])
        if isinstance(zone_meta, int | float):
            return float(zone_meta)

    # Use default for type
    defaults = metadata.get("defaults", {})
    return float(defaults.get(zone_type, 4))


def compute_allow_entry_as_exit(
    cluster_type: str,
    exit_fogs: list[dict],
    zones_meta: dict,
    zones: frozenset[str],
) -> bool:
    """Determine if a cluster's entry fog can be reused as a forward exit.

    Default: True for boss_arena and major_boss clusters.
    Overridable per zone in zone_metadata.toml.

    Args:
        cluster_type: The cluster type (boss_arena, mini_dungeon, etc.)
        exit_fogs: List of exit fog dicts
        zones_meta: The [zones] section from zone_metadata.toml
        zones: Set of zone names in this cluster

    Returns:
        Whether this cluster allows entry-as-exit reuse.
    """
    allow = cluster_type in ("boss_arena", "major_boss")

    # Per-zone overrides (any zone in cluster can override)
    for zone_name in zones:
        if zone_name not in zones_meta:
            continue
        zm = zones_meta[zone_name]
        if isinstance(zm, dict) and "allow_entry_as_exit" in zm:
            allow = bool(zm["allow_entry_as_exit"])

    return allow


# Zone type priority for determining the primary zone in a multi-zone cluster.
# Higher value = more significant zone. Ties broken alphabetically.
ZONE_TYPE_PRIORITY = {
    "other": 0,
    "underground": 1,
    "mini_dungeon": 2,
    "legacy_dungeon": 3,
    "boss_arena": 4,
    "major_boss": 5,
    "final_boss": 6,
    "start": 7,
}


def _resolve_zone_type(
    zone: str,
    zones_meta: dict,
    areas: dict[str, AreaData],
    major_zones: set[str],
    fortress_zones: set[str],
) -> str:
    """Resolve zone type from metadata override or heuristic."""
    if zone in zones_meta:
        zm = zones_meta[zone]
        if isinstance(zm, dict) and "type" in zm:
            return zm["type"]
    if zone in areas:
        return get_zone_type(areas[zone], major_zones, fortress_zones)
    return "other"


def get_primary_zone(
    zones: frozenset[str],
    zones_meta: dict,
    areas: dict[str, AreaData],
    major_zones: set[str],
    fortress_zones: set[str],
) -> str:
    """Pick the primary zone in a cluster by type priority, then alphabetically.

    The primary zone determines the cluster's type and ID prefix.
    """

    def sort_key(zone: str) -> tuple[int, str]:
        zone_type = _resolve_zone_type(
            zone, zones_meta, areas, major_zones, fortress_zones
        )
        return (-ZONE_TYPE_PRIORITY.get(zone_type, 0), zone)

    return min(zones, key=sort_key)


def _fog_leads_outside_cluster(
    fog_by_name: dict[str, FogData],
    cluster_zones: frozenset[str],
    fog_id: str,
    zone: str,
) -> bool:
    """Return True when a fog's "other side" lies outside the cluster.

    Used by the major_boss downgrade to decide whether a bidi entry fog
    reused as an exit is a legitimate alternate exit (player leaves the
    cluster via that gate) or merely a backtrack through the same zone.
    """
    fog = fog_by_name.get(fog_id)
    if fog is None:
        return False
    other = fog.bside.area if fog.aside.area == zone else fog.aside.area
    return bool(other) and other not in cluster_zones


def filter_and_enrich_clusters(
    clusters: list[Cluster],
    areas: dict[str, AreaData],
    metadata: dict,
    major_zones: set[str],
    fortress_zones: set[str],
    exclude_dlc: bool,
    exclude_overworld: bool,
    all_fogs: list[FogData] | None = None,
    world_graph: WorldGraph | None = None,
) -> list[Cluster]:
    """
    Filter out invalid clusters and enrich with type/weight/id/defeat_flag.

    Excludes:
    - Clusters with DLC zones (if exclude_dlc)
    - Clusters with overworld zones (if exclude_overworld)
    - Clusters with no entry_fogs or no exit_fogs
    - Underground clusters (large empty exploration areas)
    """
    filtered: list[Cluster] = []
    zones_meta = metadata.get("zones", {})
    matched_cluster_meta_ids: set[str] = set()
    # Lookup from fog name to parsed FogData, used by the major_boss downgrade
    # to resolve the "other side" of bidirectional entry gates (see below).
    # Empty when all_fogs is None: the downgrade then falls back to the classic
    # rule (exit's fog_id must differ from all entries').
    fog_by_name: dict[str, FogData] = {f.name: f for f in all_fogs} if all_fogs else {}

    for cluster in clusters:
        # Check if any zone should be excluded (via area tags or metadata)
        skip = False
        for zone_name in cluster.zones:
            # Check metadata exclusion
            if zone_name in zones_meta:
                zm = zones_meta[zone_name]
                if isinstance(zm, dict) and zm.get("exclude"):
                    skip = True
                    break
            if zone_name not in areas:
                continue
            if should_exclude_area(areas[zone_name], exclude_dlc, exclude_overworld):
                skip = True
                break

        if skip:
            continue

        # Skip clusters with no entry fogs
        if not cluster.entry_fogs:
            continue

        # Skip clusters with no exit fogs, unless they contain a boss zone
        # (terminal boss arenas like Placidusax are valid as final_boss nodes)
        if not cluster.exit_fogs:
            has_boss = any(areas.get(z) and areas[z].has_boss for z in cluster.zones)
            if not has_boss:
                continue

        # Determine cluster type from primary zone (highest type priority)
        primary_zone = get_primary_zone(
            cluster.zones, zones_meta, areas, major_zones, fortress_zones
        )
        cluster_type = _resolve_zone_type(
            primary_zone, zones_meta, areas, major_zones, fortress_zones
        )
        cluster.cluster_type = cluster_type or "unknown"

        # Downgrade multi-zone major_boss clusters where the boss is skippable.
        # A boss is skippable when the player can reach exit fogs from the entry
        # without passing through any boss zone (has_boss). This prevents clusters
        # like "Ashen Leyndell" (7 zones, exits in sewers/capital) from being
        # treated as mandatory boss encounters when the boss can be bypassed.
        boss_zones = frozenset(
            z for z in cluster.zones if areas.get(z) and areas[z].has_boss
        )

        if (
            cluster.cluster_type == "major_boss"
            and len(cluster.zones) > 1
            and world_graph is not None
        ):
            entry_fog_zones = {f["zone"] for f in cluster.entry_fogs}
            # Only check when entry is NOT in a boss zone (if it is, the player
            # lands directly in the boss arena and cannot avoid the fight)
            if boss_zones and not (entry_fog_zones & boss_zones):
                non_boss = frozenset(cluster.zones) - boss_zones
                reachable = world_graph.get_reachable_within(entry_fog_zones, non_boss)
                # Exits that share a fog_id with an entry fog in the same
                # zone are bidirectional gates used as the entry point.
                # Normally taking such an exit means backtracking through
                # the same gate, not a real bypass (e.g. Godskin Duo balcony:
                # the entry fog is the drop itself, only 4 exits exist, all
                # in the boss arena, so no legitimate alternate path exists).
                #
                # BUT a bidi entry is a genuine alternate exit when its other
                # side leads to a zone outside the cluster: the player can
                # turn around and leave through the same gate they entered
                # through, ending up elsewhere in the world. This matters
                # for small hub clusters like {academy_courtyard, redwolf}
                # whose only non-boss fogs are bidi gates to academy_rennala,
                # academy_rooftops, etc.: all genuinely outside the cluster.
                entry_fog_ids = {(f["fog_id"], f["zone"]) for f in cluster.entry_fogs}

                has_alternate_exit = any(
                    f["zone"] in reachable
                    and (
                        (f["fog_id"], f["zone"]) not in entry_fog_ids
                        or _fog_leads_outside_cluster(
                            fog_by_name, cluster.zones, f["fog_id"], f["zone"]
                        )
                    )
                    for f in cluster.exit_fogs
                )

                # Reject the downgrade when the post-prune cluster would have
                # fewer than 2 distinct fog_ids across entries and non-boss
                # exits: the DAG planner needs to pick an (entry, exit) pair
                # with different fog_ids, and legacy_dungeon defaults
                # allow_entry_as_exit to False. This rules out tiny hub
                # clusters like {farumazula_balcony, godskinduo} where the
                # only non-boss fog is a single bidi gate (player would
                # enter and exit through it, no actual traversal).
                post_prune_fog_ids = {f["fog_id"] for f in cluster.entry_fogs} | {
                    f["fog_id"]
                    for f in cluster.exit_fogs
                    if f["zone"] not in boss_zones
                }

                if has_alternate_exit and len(post_prune_fog_ids) >= 2:
                    cluster.cluster_type = "legacy_dungeon"
                    # Prune exit fogs in boss zones — these force mandatory
                    # boss fights in what should be a traversal cluster.
                    cluster.exit_fogs = [
                        f for f in cluster.exit_fogs if f["zone"] not in boss_zones
                    ]

        # For multi-zone boss clusters, prune exits from non-boss zones.
        # Only boss-zone exits are valid — exits in other zones would let the
        # player bypass the boss fight entirely.
        if (
            cluster.cluster_type in ("major_boss", "boss_arena")
            and len(cluster.zones) > 1
        ):
            if boss_zones:
                pruned = [f for f in cluster.exit_fogs if f["zone"] in boss_zones]
                if pruned:
                    cluster.exit_fogs = pruned

        # Update cluster ID to use the type-based primary zone
        cluster.primary_zone = primary_zone
        hash_input = ",".join(sorted(cluster.zones)).encode("utf-8")
        short_hash = hashlib.md5(hash_input).hexdigest()[:4]
        cluster.cluster_id = f"{primary_zone}_{short_hash}"

        # Calculate cluster weight with logarithmic aggregation.
        # Players traverse a path through zones, not all of them,
        # so additional zones have diminishing impact on traversal time.
        # Formula: avg_zone_weight * (1 + 0.5 * ln(n_zones))
        # A zone with a per-band table contributes three weights, a flat
        # zone the same weight three times.
        zone_weights: list[float] = []
        zone_bands: list[tuple[float, float, float]] = []
        banded = False
        for zone_name in cluster.zones:
            # Use metadata type override if available, else heuristic
            zone_type = None
            if zone_name in zones_meta:
                zm = zones_meta[zone_name]
                if isinstance(zm, dict) and "type" in zm:
                    zone_type = zm["type"]
            if zone_type is None and zone_name in areas:
                zone_type = get_zone_type(areas[zone_name], major_zones, fortress_zones)
            bands = get_zone_band_weights(zone_name, zone_type or "other", metadata)
            if bands is not None:
                banded = True
                zone_weights.append(bands[WEIGHT_BANDS.index("mid")])
                zone_bands.append(bands)
                continue
            flat = get_zone_weight(zone_name, zone_type or "other", metadata)
            zone_weights.append(flat)
            zone_bands.append((flat, flat, flat))

        n_zones = len(zone_weights)
        avg_weight = sum(zone_weights) / n_zones
        # Keep one decimal of precision: the matcher's anchor bands are
        # +/-0.5 wide, finer floats add noise without helping intra-layer
        # balance. Do not snap to a coarser grid: tried and reverted, it
        # gave off-grid clusters exact twins but left on-grid singletons
        # starved, and buys nothing now that the matcher's first band has
        # width (see docs/dag-generation.md, intra-layer weight balance).
        cluster.weight = round(avg_weight * (1 + 0.5 * math.log(n_zones)), 1)
        # Bands belong to the boss arena cluster. A boss zone also sits in
        # the dungeon cluster that leads to it: that cluster stays flat, the
        # zone counting for its mid value above.
        if banded and cluster.cluster_type in BANDED_WEIGHT_TYPES:
            # Measured minutes: kept at 0.01, like the boss weights.
            early, mid, late = (
                round(
                    sum(b[i] for b in zone_bands)
                    / n_zones
                    * (1 + 0.5 * math.log(n_zones)),
                    2,
                )
                for i in range(len(WEIGHT_BANDS))
            )
            cluster.weights = (early, mid, late)
            cluster.weight = mid

        # For boss_arena clusters with one-way internal links, remove
        # exit fogs from zones that become unreachable after traversal.
        # Only applies when the boss is in a deep zone (past the one-way),
        # forcing the player to descend.  If the boss is in the entry zone
        # (e.g. gravesite_dragonpit_boss -> postboss), exits there are fine.
        if cluster.cluster_type == "boss_arena" and cluster.oneway_entry_zones:
            deep_zones = set(cluster.zones) - cluster.oneway_entry_zones
            boss_in_deep = any(
                areas.get(z) and areas[z].defeat_flag > 0 for z in deep_zones
            )
            if boss_in_deep:
                cluster.exit_fogs = [
                    f
                    for f in cluster.exit_fogs
                    if f["zone"] not in cluster.oneway_entry_zones
                ]
                if not cluster.exit_fogs:
                    continue  # No reachable exits after pruning

        # Compute fog reuse flags
        cluster.allow_entry_as_exit = compute_allow_entry_as_exit(
            cluster.cluster_type,
            cluster.exit_fogs,
            zones_meta,
            cluster.zones,
        )

        # Find defeat_flag: check direct zone flags first, then traverse
        for zone_name in sorted(cluster.zones):
            area = areas.get(zone_name)
            if area and area.defeat_flag > 0:
                cluster.defeat_flag = area.defeat_flag
                break

        if cluster.defeat_flag == 0 and all_fogs is not None:
            # Traverse Area.To and norandom fogs to find a reachable DefeatFlag
            for zone_name in sorted(cluster.zones):
                flag = find_defeat_flag(zone_name, areas, all_fogs)
                if flag > 0:
                    cluster.defeat_flag = flag
                    break

        # Read cluster-level constraints from [clusters.<id>] section
        clusters_meta = metadata.get("clusters", {})
        if cluster.cluster_id in clusters_meta:
            matched_cluster_meta_ids.add(cluster.cluster_id)
            cm = clusters_meta[cluster.cluster_id]
            if cm.get("exclude"):
                continue
            if "weight" in cm:
                override = parse_band_weights(
                    cm["weight"],
                    f"[clusters.{cluster.cluster_id}]",
                    cluster.cluster_type,
                )
                if override is None:
                    cluster.weight = float(cm["weight"])
                    cluster.weights = None
                else:
                    cluster.weights = override
                    cluster.weight = override[WEIGHT_BANDS.index("mid")]
            cluster.proximity_groups = cm.get("proximity_groups", [])
            cluster.allowed_entries = cm.get("allowed_entries", [])
            cluster.allowed_exits = cm.get("allowed_exits", [])
            cluster.display_name_override = cm.get("display_name", "")

        filtered.append(cluster)

    # Warn about orphaned [clusters.<id>] declarations: entries in the metadata
    # file that never matched a generated cluster. Usually caused by a cluster's
    # zone set changing (content-addressed IDs rotate), silently no-opping the
    # proximity_groups/weight/exclude overrides.
    declared_ids = set(metadata.get("clusters", {}).keys())
    orphans = declared_ids - matched_cluster_meta_ids
    for orphan_id in sorted(orphans):
        print(
            f"  Warning: [clusters.{orphan_id}] in metadata does not match "
            f"any generated cluster (override ignored)",
            file=sys.stderr,
        )

    return filtered


# =============================================================================
# Output
# =============================================================================


def build_zone_maps(
    clusters: list[Cluster],
    areas: dict[str, AreaData],
) -> dict[str, str]:
    """
    Build zone→map mapping for all zones in clusters.

    Takes the first (primary) map from each zone's map list.
    """
    zone_maps: dict[str, str] = {}

    # Collect all zones from clusters
    all_zones: set[str] = set()
    for cluster in clusters:
        all_zones.update(cluster.zones)

    # Build mapping
    for zone_name in sorted(all_zones):
        if zone_name in areas:
            area = areas[zone_name]
            if area.maps:
                zone_maps[zone_name] = area.maps[0]  # Primary map

    return zone_maps


def build_zone_conflicts(metadata: dict) -> dict[str, list[str]]:
    """Extract zone conflicts from metadata.

    Returns a dict mapping zone_name → list of conflicting zone names.
    Only includes zones that have conflicts declared.
    """
    zones_meta = metadata.get("zones", {})
    conflicts: dict[str, list[str]] = {}
    for zone_name, zm in zones_meta.items():
        if isinstance(zm, dict) and "conflicts_with" in zm:
            conflicts[zone_name] = zm["conflicts_with"]
    return conflicts


def build_zone_names(
    clusters: list[Cluster],
    areas: dict[str, AreaData],
) -> dict[str, str]:
    """Build zone→display_name mapping from area text fields.

    Args:
        clusters: List of clusters to extract zones from
        areas: Parsed area data with text (display name) fields

    Returns:
        Dictionary mapping zone name to display name
    """
    all_zones: set[str] = set()
    for cluster in clusters:
        all_zones.update(cluster.zones)

    zone_names: dict[str, str] = {}
    for zone_name in sorted(all_zones):
        if zone_name not in areas:
            continue
        area = areas[zone_name]
        # Prefer BossText for boss zones (e.g., "Leyndell - Godfrey" instead
        # of "Leyndell - Erdtree Sanctuary") for consistency with other boss
        # arenas that already use the boss name as their Text.
        if area.boss_text:
            zone_names[zone_name] = area.boss_text
        elif area.text:
            zone_names[zone_name] = area.text

    return zone_names


def _pick_display_name(
    cluster: Cluster,
    areas: dict[str, AreaData],
    zone_names: dict[str, str],
) -> str:
    """Pick the best display name for a cluster.

    For legacy_dungeon clusters that contain boss zones, prefer a non-boss
    zone's name (location name like "Academy of Raya Lucaria after Red Wolf")
    over a boss zone's name (boss name like "Red Wolf of Radagon").

    Only legacy_dungeon gets this treatment. For smaller cluster types
    (mini_dungeon, boss_arena, major_boss, final_boss), the boss name is
    a natural display name since it identifies the encounter.
    """
    zones = [cluster.primary_zone] + sorted(cluster.zones - {cluster.primary_zone})

    if cluster.cluster_type == "legacy_dungeon":
        # Prefer non-boss zones for legacy dungeon display names
        for zone in zones:
            area = areas.get(zone)
            if area and not area.has_boss and zone in zone_names:
                return zone_names[zone]

    # Default: use first zone with a name (primary zone first)
    for zone in zones:
        if zone in zone_names:
            return zone_names[zone]

    return cluster.cluster_id


def load_tag_names(tags_path: Path) -> dict[int, str]:
    """Entity id -> name from boss_arena_tags.json, empty if the file is missing."""
    if not tags_path.exists():
        return {}
    with open(tags_path, encoding="utf-8") as f:
        tags = json.load(f)
    return {int(eid): entry["name"] for eid, entry in tags.items() if entry.get("name")}


def parse_boss_names(
    enemy_txt_path: Path, tag_names: dict[int, str] | None = None
) -> dict[int, str]:
    """Parse enemy.txt to build a DefeatFlag -> boss display name mapping.

    Reads ItemRandomizer's enemy.txt (YAML) and extracts Names.Key (else
    ExtraName) for each boss entity that has a DefeatFlag. A boss fought
    alongside a named helper (a duo, a trio) takes its ``tag_names`` entry
    instead, the fight's name, as speedfog.enemy_data names randomized
    placements. Strips numeric phase suffixes ("Fire Giant 2" -> "Fire
    Giant") so multi-phase bosses get clean names.

    Args:
        enemy_txt_path: Path to enemy.txt (from ItemRandomizer's diste/Base/)
        tag_names: Entity id -> boss_arena_tags.json name (load_tag_names)

    Returns:
        Mapping of DefeatFlag (int) -> canonical boss name (str).
        Empty dict if file is missing.
    """
    if not enemy_txt_path.exists():
        return {}

    with open(enemy_txt_path, encoding="utf-8") as f:
        data = yaml.safe_load(f)

    def key_name(entry: dict[str, Any]) -> str | None:
        important = entry.get("Important") or {}
        return (important.get("Names") or {}).get("Key")

    entries = data.get("Enemies", [])
    # Helpers without a name (a horse, summoned spirits, adds) are no group.
    group_owners = {
        int(entry["OwnedBy"])
        for entry in entries
        if entry.get("Class") == "Helper" and entry.get("OwnedBy") and key_name(entry)
    }

    boss_names: dict[int, str] = {}
    for entry in entries:
        defeat_flag = entry.get("DefeatFlag")
        entry_class = entry.get("Class", "")
        # Prefer the canonical Important.Names.Key (cleaner than the legacy
        # ExtraName: no Boss/Duo suffixes, proper full names, typo fixes);
        # fall back to ExtraName when no Key is present.
        name = key_name(entry) or entry.get("ExtraName")
        if entry.get("ID") in group_owners and tag_names:
            name = tag_names.get(int(entry["ID"]), name)
        if not defeat_flag or not name or entry_class not in _BOSS_CLASSES:
            continue
        clean_name = _PHASE_SUFFIX_RE.sub("", name)
        boss_names[int(defeat_flag)] = clean_name

    return boss_names


def clusters_to_json(
    clusters: list[Cluster],
    areas: dict[str, AreaData],
    metadata: dict | None = None,
    boss_names: dict[int, str] | None = None,
) -> dict:
    """Convert clusters to JSON-serializable format with zone→map mapping."""
    zone_maps = build_zone_maps(clusters, areas)
    zone_names = build_zone_names(clusters, areas)
    zone_conflicts = build_zone_conflicts(metadata or {})

    cluster_list = []
    for c in sorted(clusters, key=lambda x: x.cluster_id):
        entry: dict[str, Any] = {
            "id": c.cluster_id,
            "zones": [c.primary_zone] + sorted(c.zones - {c.primary_zone}),
            "type": c.cluster_type,
            "display_name": c.display_name_override
            or _pick_display_name(c, areas, zone_names),
            "weight": c.weight,
            **(
                {"weights": dict(zip(WEIGHT_BANDS, c.weights, strict=True))}
                if c.weights is not None
                else {}
            ),
            "entry_fogs": c.entry_fogs,
            "exit_fogs": c.exit_fogs,
        }
        # Only emit defeat_flag / boss_name for clusters that actually
        # represent a boss fight. A non-boss cluster can still carry a
        # defeat_flag either via traversal during flag assignment (L1797)
        # or via a major_boss → legacy_dungeon downgrade when the boss is
        # skippable (L1714). In both cases the flag must not leak into
        # clusters.json: patch_graph_boss_placements would otherwise treat
        # the node as a boss node.
        if c.defeat_flag > 0 and c.cluster_type in (
            "boss_arena",
            "major_boss",
            "final_boss",
        ):
            entry["defeat_flag"] = c.defeat_flag
            if boss_names and c.defeat_flag in boss_names:
                entry["boss_name"] = boss_names[c.defeat_flag]
        if c.allow_entry_as_exit:
            entry["allow_entry_as_exit"] = True
        if c.proximity_groups:
            entry["proximity_groups"] = c.proximity_groups
        if c.allowed_entries:
            entry["allowed_entries"] = c.allowed_entries
        if c.allowed_exits:
            entry["allowed_exits"] = c.allowed_exits
        cluster_list.append(entry)

    return {
        "version": "1.11",
        "generated_from": "fog.txt",
        "cluster_count": len(clusters),
        "zone_maps": zone_maps,
        "zone_names": zone_names,
        "zone_conflicts": zone_conflicts,
        "clusters": cluster_list,
    }


# =============================================================================
# CLI
# =============================================================================


def main() -> int:
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Generate clusters.json from FogRando's fog.txt",
    )
    parser.add_argument(
        "fog_txt",
        type=Path,
        help="Path to fog.txt input file",
    )
    parser.add_argument(
        "output",
        type=Path,
        help="Path to output clusters.json",
    )
    parser.add_argument(
        "--metadata",
        type=Path,
        default=None,
        help="Path to zone_metadata.toml (optional)",
    )
    parser.add_argument(
        "--map-splits",
        type=Path,
        default=None,
        help="Path to map_splits.toml (default: <fog_txt dir>/map_splits.toml)",
    )
    parser.add_argument(
        "--exclude-dlc",
        action="store_true",
        default=False,
        help="Exclude DLC zones (default: False)",
    )
    parser.add_argument(
        "--exclude-overworld",
        action="store_true",
        default=True,
        help="Exclude overworld zones (default: True)",
    )
    parser.add_argument(
        "--include-overworld",
        action="store_true",
        help="Include overworld zones",
    )
    parser.add_argument(
        "--verbose",
        "-v",
        action="store_true",
        help="Verbose output",
    )

    args = parser.parse_args()

    exclude_dlc = args.exclude_dlc
    exclude_overworld = args.exclude_overworld and not args.include_overworld

    if not args.fog_txt.exists():
        print(f"Error: Input file not found: {args.fog_txt}", file=sys.stderr)
        return 1

    # Load and parse fog.txt
    print(f"Loading {args.fog_txt}...")
    try:
        parsed = parse_fog_txt(args.fog_txt)
    except yaml.YAMLError as e:
        print(f"Error parsing YAML: {e}", file=sys.stderr)
        return 1

    areas = parsed["areas"]
    entrances = parsed["entrances"]
    warps = parsed["warps"]
    key_items = parsed["key_items"] | KEY_ITEMS  # Merge with built-in list

    print(f"Parsed {len(areas)} areas, {len(entrances)} entrances, {len(warps)} warps")
    print(f"Known key items: {len(key_items)}")

    # Inject synthetic zones/fogs (map splits) before any downstream pass
    map_splits_path = args.map_splits or args.fog_txt.parent / "map_splits.toml"
    splits = load_map_splits(map_splits_path)
    if any(splits.values()):
        inject_map_splits(parsed, splits)
        areas = parsed["areas"]  # re-alias after mutation
        entrances = parsed["entrances"]
        print(
            f"Map splits: +{len(splits['zones'])} zones, +{len(splits['fogs'])} fogs, "
            f"+{len(splits['arrivals'])} arrivals, +{len(splits['waygates'])} waygates, "
            f"{len(splits['barriers'])} barriers (wrapper only)"
        )

    # Parse boss names from enemy.txt (if available)
    enemy_txt_path = args.fog_txt.parent / "enemy.txt"
    tags_path = args.fog_txt.parent / "boss_arena_tags.json"
    tag_names = load_tag_names(tags_path)
    if not tag_names:
        print(
            f"Warning: {tags_path} not found, group fights keep their first boss's name",
            file=sys.stderr,
        )
    boss_names = parse_boss_names(enemy_txt_path, tag_names)
    if boss_names:
        print(f"Boss names: {len(boss_names)} entries from enemy.txt")

    # Identify evergaol zones (propagate tag from warps to zones)
    evergaol_zones = get_evergaol_zones(entrances, warps)
    if args.verbose:
        print(f"Evergaol zones to exclude: {len(evergaol_zones)}")

    # Get zones to process (exclude DLC/overworld/evergaol at zone level)
    zones_to_process: set[str] = set()
    for name, area in areas.items():
        if name in evergaol_zones:
            continue  # Exclude evergaol zones
        if not should_exclude_area(area, exclude_dlc, exclude_overworld):
            zones_to_process.add(name)

    print(f"Zones to process: {len(zones_to_process)}")

    # Load metadata early — opensplit overrides feed into classify_fogs and
    # no_drop_to cuts feed into the world graph before flood-fill.
    metadata = load_metadata(args.metadata)
    opensplit_warp_ids = extract_opensplit_warp_ids(metadata)
    # Arrival warps are opensplit by construction (only their BSide is core).
    opensplit_warp_ids.update(str(arrival["id"]) for arrival in splits["arrivals"])
    if opensplit_warp_ids:
        print(f"  Opensplit overrides: {sorted(opensplit_warp_ids)}")

    # Build world graph (only include edges between allowed zones)
    print("Building world graph...")
    world_graph = build_world_graph(
        areas,
        key_items,
        allowed_zones=zones_to_process,
        no_drop_to=extract_no_drop_to(metadata),
    )

    if args.verbose:
        edge_count = sum(len(edges) for edges in world_graph.edges.values())
        print(f"  Graph has {len(world_graph.edges)} nodes, {edge_count} edges")

    # Classify fogs
    print("Classifying fogs...")
    zone_fogs = classify_fogs(
        entrances, warps, areas, opensplit_warp_ids=opensplit_warp_ids
    )
    print(f"  Found fogs for {len(zone_fogs)} zones")

    # Grant optional extra entry/exit roles to map_splits synthetic fog sides
    # (e.g. reverse routes through a split zone) and drop the bside entry of
    # exit_only fogs. Must run after classify_fogs.
    if splits["fogs"]:
        fogs_by_name: dict[str, list[FogData]] = defaultdict(list)
        for f in entrances:
            fogs_by_name[f.name].append(f)
        apply_map_splits_side_roles(zone_fogs, splits, fogs_by_name)

    # Identify major boss zones (connected to fog gates with 'major' tag)
    major_zones = get_major_zones(entrances, warps)
    if args.verbose:
        print(f"  Major boss zones: {len(major_zones)}")

    # Identify fortress zones (mini-fortresses with fortressonly legacy fogs)
    fortress_zones = get_fortress_zones(warps, entrances)
    if args.verbose:
        print(f"  Fortress zones: {len(fortress_zones)}")

    # Generate clusters
    print("Generating clusters...")
    clusters = generate_clusters(zones_to_process, world_graph)
    print(f"  Generated {len(clusters)} raw clusters")

    # Apply cluster merges (must happen before fog computation)
    clusters = apply_cluster_merges(clusters, metadata, zone_fogs=zone_fogs)

    # Compute fogs for each cluster
    for cluster in clusters:
        compute_cluster_fogs(
            cluster, world_graph, zone_fogs, opensplit_warp_ids=opensplit_warp_ids
        )

    # Deduplicate clusters (pruning may have made some zone sets identical)
    seen_pruned: set[frozenset[str]] = set()
    unique_clusters: list[Cluster] = []
    for cluster in clusters:
        if cluster.zones not in seen_pruned:
            seen_pruned.add(cluster.zones)
            unique_clusters.append(cluster)
    if len(unique_clusters) < len(clusters):
        print(f"  Deduplicated {len(clusters) - len(unique_clusters)} pruned clusters")
    clusters = unique_clusters

    # Filter and enrich
    print("Filtering and enriching clusters...")
    all_fogs = entrances + warps
    clusters = filter_and_enrich_clusters(
        clusters,
        areas,
        metadata,
        major_zones,
        fortress_zones,
        exclude_dlc,
        exclude_overworld,
        all_fogs=all_fogs,
        world_graph=world_graph,
    )
    print(f"  Final cluster count: {len(clusters)}")

    # Output statistics
    if args.verbose:
        by_type: dict[str, int] = defaultdict(int)
        for c in clusters:
            by_type[c.cluster_type] += 1
        print("  Clusters by type:")
        for t, count in sorted(by_type.items()):
            print(f"    {t}: {count}")

    # Write output
    output_data = clusters_to_json(clusters, areas, metadata, boss_names=boss_names)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with open(args.output, "w", encoding="utf-8") as f:
        json.dump(output_data, f, indent=2)

    print(f"Wrote {args.output}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
