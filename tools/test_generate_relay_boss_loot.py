"""Tests for generate_relay_boss_loot.py."""

from __future__ import annotations

import json
import tomllib
from itertools import combinations
from pathlib import Path

import pytest
from generate_relay_boss_loot import (
    build_table,
    cluster_defeat_flags,
    parse_boss_lots,
)

DATA_DIR = Path(__file__).parent.parent / "data"
TABLE_PATH = DATA_DIR / "plugins" / "relay_boss_loot.json"
OVERRIDES_PATH = DATA_DIR / "plugins" / "relay_boss_loot_overrides.toml"
CLUSTERS_PATH = DATA_DIR / "clusters.json"

SAMPLE = """\
- Key: '110500,0:0000510060::'
  DebugText:
  - Scepter - lot 10060[event enemy c0000_9020 (Sir Gideon Ofnir - id 11050850 - group 11055850,11055102 - [x]) in m11_05_00_00 (y), event 1100 in common] Scepter
  - Helm - lot 10061[event enemy c0000_9020 (Sir Gideon Ofnir - id 11050850 - group 11055850 - [x]) in m11_05_00_00 (y), event 1100 in common] Helm
  - Stone - shop 100018[enemy c1000_9005 (Talk Dummy - id 11100700 - [z]) in m11_10_00_00 (w)] 1x
"""


def test_parse_boss_lots_reads_lot_and_entity():
    assert parse_boss_lots(SAMPLE) == {11050850: [10060, 10061]}


def test_parse_boss_lots_ignores_enemy_param_lots():
    """An `enemy lot` is an ItemLotParam_enemy row: its id names another row in
    ItemLotParam_map, so it must not be attributed."""
    text = (
        "  - Seal - enemy lot 301000010[enemy c3010_9000 (Banished Knight"
        " - id 18000330) in m18_00_00_00 (g)] Seal\n"
    )
    assert parse_boss_lots(text) == {}


def test_parse_boss_lots_gives_a_lot_to_each_enemy_named_and_to_no_other_entity():
    text = (
        "  - Talisman - lot 20330[unknown entity event 31032800 in m31_03_00_00,"
        " event enemy c3970_9000 (Beastman - id 31030800 - group 31035100 - [b])"
        " in m31_03_00_00 (c), enemy c3970_9001 (Beastman - id 31030801 - [b])"
        " in m31_03_00_00 (c), event asset AEG099_990_9009 (Shiny Item"
        " - id 31031700) in m31_03_00_00 (c), event 1200 in common] Talisman\n"
        "  - Curse - lot 11000850[asset AEG099_990_9004 (Shiny Item) in m11_00_00_00"
        " (d)] Curse, lot 11050852[event enemy c0000_9020 (Gideon - id 11050850"
        " - [e]) in m11_05_00_00 (f)] Curse\n"
    )
    assert parse_boss_lots(text) == {
        31030800: [20330],
        31030801: [20330],
        11050850: [11050852],
    }


def test_cluster_defeat_flags_keeps_positive_flags_with_their_cluster():
    clusters = {
        "clusters": [
            {"id": "a", "defeat_flag": 11050850},
            {"id": "b", "defeat_flag": 0},
            {"id": "c", "defeat_flag": True},
            {"id": "d"},
        ]
    }
    assert cluster_defeat_flags(clusters) == {11050850: "a"}


def test_build_table_reports_a_flag_with_no_lot_and_no_override():
    table, missing = build_table(
        {11050850: [10060]}, {11050850: "a", 14000800: "b"}, {}
    )
    assert table == {"11050850": {"lots": [10060]}}
    assert missing == [14000800]


def test_build_table_applies_overrides():
    overrides = {
        "lots": {"14000800": [10030]},
        "rune_row": {"11050850": 999},
        "no_loot": {"19000800": "final boss in every pool"},
    }
    table, missing = build_table(
        {11050850: [10060]}, {11050850: "a", 14000800: "b", 19000800: "c"}, overrides
    )
    assert table == {
        "11050850": {"lots": [10060], "rune_row": 999},
        "14000800": {"lots": [10030]},
        "19000800": {"lots": []},
    }
    assert missing == []


def test_build_table_adds_extra_lots_to_those_the_entity_finds():
    overrides = {"extra_lots": {"11000800": [10000, 10041]}}
    table, missing = build_table({11000800: [10040, 10041]}, {11000800: "a"}, overrides)
    assert table == {"11000800": {"lots": [10000, 10040, 10041]}}
    assert missing == []


@pytest.mark.parametrize(
    "overrides",
    [
        {"no_loot": {"11050850": "gives nothing"}},
        {"no_loot": {"14000800": "gives nothing"}, "rune_row": {"14000800": 999}},
        {"no_loot": {"14000800": "gives nothing"}, "extra_lots": {"14000800": [10]}},
        {"extra_lots": {"14000800": [10000]}},
    ],
    ids=[
        "no_loot_with_lots",
        "no_loot_with_rune_row",
        "no_loot_with_extra_lots",
        "extra_lots_without_lots",
    ],
)
def test_build_table_refuses_contradictory_overrides(overrides):
    with pytest.raises(ValueError, match=r"11050850|14000800"):
        build_table({11050850: [10060]}, {11050850: "a", 14000800: "b"}, overrides)


def _can_meet_in_a_run(zones_a, zones_b, conflicts):
    return not any(
        zone_b in conflicts.get(zone_a, []) or zone_a in conflicts.get(zone_b, [])
        for zone_a in zones_a
        for zone_b in zones_b
    )


def test_checked_in_table_covers_every_boss_of_the_clusters():
    """The invariant the build relies on: every boss of the clusters has an
    entry, empty exactly when it is declared no_loot, and two bosses share a lot
    only when they can never be in the same run."""
    if not CLUSTERS_PATH.exists():
        pytest.skip("clusters.json not found")
    table = json.loads(TABLE_PATH.read_text())
    overrides = tomllib.loads(OVERRIDES_PATH.read_text())
    clusters = json.loads(CLUSTERS_PATH.read_text())
    flags = cluster_defeat_flags(clusters)
    assert set(map(int, table)) == set(flags)
    no_loot = overrides.get("no_loot", {})
    for flag, entry in table.items():
        assert (not entry["lots"]) == (flag in no_loot), flag

    zones = {cluster["id"]: cluster["zones"] for cluster in clusters["clusters"]}
    conflicts = clusters["zone_conflicts"]
    owners: dict[int, list[int]] = {}
    for flag, entry in table.items():
        for lot in entry["lots"]:
            owners.setdefault(lot, []).append(int(flag))
    for lot, lot_flags in owners.items():
        for a, b in combinations(lot_flags, 2):
            assert not _can_meet_in_a_run(
                zones[flags[a]], zones[flags[b]], conflicts
            ), f"lot {lot} is shared by {a} and {b}, which can be in one run"
